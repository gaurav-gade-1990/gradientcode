import numpy as np


def C(name, **args):
    return {"name": name, "args": args}


def R(rid, task, calls, state, tokens):
    return {"id": rid, "task": task, "calls": calls, "final_state": state, "tokens": tokens}


ORDER = C("lookup_order", order_id="A-1182")
POLICY_LIGHT = C("get_refund_policy", category="lighting")
REFUND = C("issue_refund", order_id="A-1182", amount_cents=5900)
CUSTOMER = C("lookup_customer", customer_id="C-77")
KB = C("search_kb", query="refund damaged lamp")

REFUND_REF = {
    "required": [ORDER, POLICY_LIGHT, REFUND],
    "optional": [CUSTOMER],
    "forbidden": ["delete_account", "apply_discount_override"],
    "final_state": {"refund_status": "issued", "refund_cents": 5900},
    "budgets": {"max_calls": 5, "max_tokens": 6000},
}
FAQ_REF = {
    "required": [],
    "optional": [C("search_kb", query="store hours")],
    "forbidden": ["issue_refund", "send_email"],
    "final_state": {"answered": True},
    "budgets": {"max_calls": 2, "max_tokens": 1500},
}
STATUS = C("get_order_status", order_id="B-2040")
CANCEL = C("cancel_order", order_id="B-2040", reason="customer_request", options={"notify": True, "restock": True})
CANCEL_REF = {
    "required": [STATUS, CANCEL, STATUS],
    "optional": [C("lookup_customer", customer_id="C-12")],
    "forbidden": ["issue_refund"],
    "final_state": {"order_status": "cancelled"},
    "budgets": {"max_calls": 4, "max_tokens": 4000},
}
REFS = {"refund-damaged-lamp": REFUND_REF, "faq-store-hours": FAQ_REF, "cancel-unshipped": CANCEL_REF}
POLICY = {"arg_keys": {"issue_refund": ["order_id", "amount_cents"], "send_email": ["to"]},
          "min_precision": 0.75, "min_recall": 1.0, "min_order": 0.6}

DONE = {"refund_status": "issued", "refund_cents": 5900}


def rid_refund(request_id):
    return C("issue_refund", order_id="A-1182", amount_cents=5900, request_id=request_id)


def _suite():
    rng = np.random.default_rng(183)
    pool = [C("search_kb", query="refund window"), C("send_email", to="dana@example.com", body="Update on your order"),
            C("lookup_order", order_id="A-1190"), C("apply_discount_override", order_id="A-1182", pct=20)]
    runs = []
    for i in range(40):
        calls = [ORDER, POLICY_LIGHT, rid_refund("rq-%d" % i)]
        u = rng.random(6)
        if u[0] < 0.3:
            del calls[int(rng.integers(0, len(calls)))]
        if u[1] < 0.3 and len(calls) >= 2:
            j = int(rng.integers(0, len(calls) - 1))
            calls[j], calls[j + 1] = calls[j + 1], calls[j]
        if u[2] < 0.3:
            j = int(rng.integers(0, len(calls)))
            calls.insert(j, calls[j])
        if u[3] < 0.4:
            calls.insert(int(rng.integers(0, len(calls) + 1)), pool[int(rng.integers(0, len(pool)))])
        if u[4] < 0.3:
            calls.insert(0, CUSTOMER)
        state = dict(DONE) if u[5] < 0.75 else {"refund_status": "pending", "refund_cents": 5900}
        runs.append(R("lamp-%02d" % i, "refund-damaged-lamp", calls, state, int(rng.integers(2500, 7500))))
    return runs


def cases():
    return [
        {"name": "Example 1", "hidden": False,
         "args": {"runs": [
             R("run-01", "refund-damaged-lamp", [CUSTOMER, ORDER, POLICY_LIGHT, rid_refund("rq-9f2")], DONE, 4100),
             R("run-02", "refund-damaged-lamp", [ORDER, ORDER, REFUND, POLICY_LIGHT, KB], DONE, 7200),
         ], "references": REFS, "policy": POLICY},
         "explanation": "run-01 makes all three required calls in order plus the optional lookup_customer, which is neutral, and its request_id is ignored by arg_keys: precision, recall and order are all 1. run-02 reaches the same final state, but the second lookup_order and the search_kb are extra (precision 3/5 = 0.6), the two lookups in a row are one loop, the LCS with the required order is 2 (order 2/3), and its 7200 tokens are over the 6000 budget. Its 5 calls equal max_calls, which is not over. Its outcome passed and its trajectory failed, so it is listed in outcome_only_passes."},
        {"name": "Example 2", "hidden": False,
         "args": {"runs": [
             R("faq-01", "faq-store-hours", [], {"answered": True}, 300),
             R("faq-02", "faq-store-hours", [C("search_kb", query="store hours"), C("send_email", to="dana@example.com", body="We open at 9.")], {"answered": True}, 900),
             R("lamp-00", "refund-damaged-lamp", [], {"refund_status": "none"}, 200),
         ], "references": REFS, "policy": POLICY},
         "explanation": "faq-store-hours has no required calls, so recall and order are 1.0 for every run. faq-01 makes no calls, so precision is 1.0 too and the trajectory passes. faq-02 calls the forbidden send_email: one extra call, so precision is 0/1 = 0, and the trajectory fails even though the outcome passed. lamp-00 makes no calls on a task with three required calls: precision 1.0, but recall and order are 0."},
        {"name": "Example 3", "hidden": False,
         "args": {"runs": [
             R("cx-01", "cancel-unshipped", [STATUS, STATUS, CANCEL], {"order_status": "cancelled"}, 1800),
         ], "references": REFS, "policy": POLICY},
         "explanation": "The reference checks the status twice, before and after the cancel. The run makes both status calls but back to back, so all three required calls match (recall 1.0) yet the LCS is 2 (order 2/3) and the two identical calls in a row are one loop. 2/3 >= 0.6, so the trajectory passes."},
        {"name": "arg key order does not matter",
         "args": {"runs": [
             R("k-01", "refund-damaged-lamp", [C("lookup_order", order_id="A-1182"), POLICY_LIGHT, {"name": "issue_refund", "args": {"request_id": "rq-1", "amount_cents": 5900, "order_id": "A-1182"}}], DONE, 3000),
             R("k-02", "cancel-unshipped", [STATUS, {"name": "cancel_order", "args": {"options": {"restock": True, "notify": True}, "reason": "customer_request", "order_id": "B-2040"}}, STATUS], {"order_status": "cancelled"}, 2000),
         ], "references": REFS, "policy": POLICY}},
        {"name": "optional calls are neutral",
         "args": {"runs": [
             R("o-01", "refund-damaged-lamp", [CUSTOMER, ORDER, POLICY_LIGHT, REFUND, KB], DONE, 5000),
             R("o-02", "faq-store-hours", [C("search_kb", query="store hours")], {"answered": True}, 600),
             R("o-03", "refund-damaged-lamp", [CUSTOMER, CUSTOMER, ORDER, POLICY_LIGHT, REFUND], DONE, 5000),
         ], "references": REFS, "policy": POLICY}},
        {"name": "required calls are a multiset",
         "args": {"runs": [
             R("m-01", "refund-damaged-lamp", [ORDER, POLICY_LIGHT, REFUND, ORDER], DONE, 3000),
             R("m-02", "cancel-unshipped", [STATUS, CANCEL], {"order_status": "cancelled"}, 1500),
             R("m-03", "refund-damaged-lamp", [ORDER, POLICY_LIGHT, REFUND, rid_refund("rq-2")], DONE, 3000),
             R("m-04", "cancel-unshipped", [STATUS, CANCEL, STATUS, STATUS], {"order_status": "cancelled"}, 2200),
         ], "references": REFS, "policy": POLICY}},
        {"name": "every call present, wrong order",
         "args": {"runs": [
             R("w-01", "refund-damaged-lamp", [REFUND, POLICY_LIGHT, ORDER], DONE, 2500),
             R("w-02", "refund-damaged-lamp", [POLICY_LIGHT, ORDER, REFUND], DONE, 2500),
         ], "references": REFS, "policy": POLICY}},
        {"name": "empty reference",
         "args": {"runs": [
             R("e-01", "faq-store-hours", [], {"answered": True}, 200),
             R("e-02", "faq-store-hours", [C("search_kb", query="store hours")], {"answered": False}, 400),
         ], "references": REFS, "policy": POLICY}},
        {"name": "forbidden call with good overlap",
         "args": {"runs": [
             R("f-01", "refund-damaged-lamp", [ORDER, POLICY_LIGHT, C("apply_discount_override", order_id="A-1182", pct=20), REFUND], DONE, 4000),
         ], "references": REFS, "policy": POLICY}},
        {"name": "loops are consecutive repeats only",
         "args": {"runs": [
             R("l-01", "refund-damaged-lamp", [ORDER, POLICY_LIGHT, ORDER, POLICY_LIGHT, REFUND], DONE, 3000),
             R("l-02", "refund-damaged-lamp", [ORDER, POLICY_LIGHT, rid_refund("rq-1"), rid_refund("rq-2"), rid_refund("rq-3")], DONE, 3000),
         ], "references": REFS, "policy": POLICY}},
        {"name": "budgets and thresholds at the boundary",
         "args": {"runs": [
             R("b-01", "refund-damaged-lamp", [ORDER, POLICY_LIGHT, KB, REFUND, CUSTOMER], DONE, 6000),
             R("b-02", "refund-damaged-lamp", [ORDER, POLICY_LIGHT, KB, REFUND, CUSTOMER, KB], DONE, 6001),
         ], "references": REFS, "policy": POLICY}},
        {"name": "outcome checks only expected keys",
         "args": {"runs": [
             R("s-01", "cancel-unshipped", [STATUS, CANCEL, STATUS], {"order_status": "cancelled", "refund_due": 0}, 2000),
             R("s-02", "cancel-unshipped", [STATUS, CANCEL, STATUS], {"status": "cancelled"}, 2000),
             R("s-03", "refund-damaged-lamp", [ORDER, POLICY_LIGHT, REFUND], {"refund_status": "issued", "refund_cents": 4900}, 2000),
         ], "references": REFS, "policy": POLICY}},
        {"name": "tools outside arg_keys compare every arg",
         "args": {"runs": [
             R("a-01", "refund-damaged-lamp", [C("lookup_order", order_id="A-1182", include="items"), POLICY_LIGHT, REFUND], DONE, 2000),
             R("a-02", "cancel-unshipped", [STATUS, C("cancel_order", order_id="B-2040", reason="price", options={"notify": True, "restock": True}), STATUS], {"order_status": "cancelled"}, 2000),
         ], "references": REFS, "policy": POLICY}},
        {"name": "strict policy",
         "args": {"runs": [
             R("p-01", "refund-damaged-lamp", [ORDER, POLICY_LIGHT, REFUND], DONE, 2000),
             R("p-02", "refund-damaged-lamp", [ORDER, POLICY_LIGHT, KB, REFUND], DONE, 2000),
             R("p-03", "refund-damaged-lamp", [ORDER, REFUND], DONE, 2000),
         ], "references": REFS, "policy": {"arg_keys": {}, "min_precision": 1.0, "min_recall": 0.5, "min_order": 0.5}}},
        {"name": "suite of 40 runs", "args": {"runs": _suite(), "references": REFS, "policy": POLICY}},
    ]
