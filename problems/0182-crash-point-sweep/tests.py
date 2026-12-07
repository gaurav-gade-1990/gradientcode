def step(name, side_effect, key, *results):
    return {"name": name, "side_effect": side_effect, "idempotency_key": key, "results": list(results)}


ORDER = [
    step("load_order", False, None, "order A-1182: 1x LAMP-2, $84.00"),
    step("charge_card", True, "A-1182:charge", "ch_001", "ch_002"),
    step("send_receipt", True, None, "msg_001", "msg_002"),
]

REFUND = [
    step("fetch_ticket", False, None, "T-88: lamp arrived broken"),
    step("issue_refund", True, None, "re_001", "re_002"),
    step("post_slack", True, None, "slack_001", "slack_002"),
]

SUPPORT = [
    step("classify_ticket", False, None, "billing"),
    step("draft_reply", False, None, "Sorry about the double charge...", "We have refunded you..."),
    step("send_email", True, "T-88:email", "em_001", "em_002"),
    step("close_ticket", True, None, "closed_001", "closed_002"),
]

FULFILL = [
    step("reserve_stock", True, "A-1182:reserve", "res_001", "res_002"),
    step("charge_card", True, "A-1182:charge", "ch_001", "ch_002"),
    step("create_shipment", True, None, "1Z001", "1Z002"),
    step("send_email", True, None, "em_001", "em_002"),
    step("update_crm", True, None, "crm_001", "crm_002"),
]

ONBOARD = [
    step("lookup_account", False, None, {"account": "acme", "seats": 40}),
    step("create_workspace", True, "acme:ws", "ws_001", "ws_002"),
    step("invite_admin", True, None, "inv_001", "inv_002", "inv_003"),
    step("summarize_plan", False, None, "Plan: Team, 40 seats", "Plan: Team (40)"),
    step("provision_seats", True, "acme:seats", "seats_001", "seats_002"),
    step("send_welcome", True, None, "wel_001", "wel_002"),
    step("notify_sales", True, None, "sl_001", "sl_002"),
    step("log_audit", False, None, "audit ok"),
]


def cases():
    return [
        {"name": "Example 1", "hidden": False,
         "args": {"workflow": {"steps": ORDER}, "checkpoint_policy": {"every": 1, "write": "after_effect"}},
         "explanation": "A checkpoint after every step. Crashing before a step's effect re-runs nothing. Crashing after an effect "
                        "re-runs that step: charge_card is deduped by its key and returns ch_001 again, but send_receipt has no "
                        "key, so the customer gets a second receipt and the output changes. Both need a key; only send_receipt "
                        "is missing one."},
        {"name": "Example 2", "hidden": False,
         "args": {"workflow": {"steps": REFUND}, "checkpoint_policy": {"every": 2, "write": "after_effect"}},
         "explanation": "A checkpoint only after step 1. post_slack is never covered by a checkpoint, so even a crash at k = 3, after "
                        "every step has finished, resumes from step 2 and posts to Slack twice."},
        {"name": "Example 3", "hidden": False,
         "args": {"workflow": {"steps": REFUND}, "checkpoint_policy": {"every": 1, "write": "before_effect"}},
         "explanation": "Each step is marked done before its effect runs. Nothing is ever duplicated, but a crash between the "
                        "checkpoint and the effect loses that step, and a crash after the effect loses its result (None)."},
        {"name": "every step keyed is clean",
         "args": {"workflow": {"steps": [step("reserve_stock", True, "A-1:reserve", "res_001", "res_002"),
                                         step("charge_card", True, "A-1:charge", "ch_001", "ch_002")]},
                  "checkpoint_policy": {"every": 1, "write": "after_effect"}}},
        {"name": "nondeterministic read is re-run",
         "args": {"workflow": {"steps": SUPPORT}, "checkpoint_policy": {"every": 2, "write": "after_effect"}}},
        {"name": "uncheckpointed tail",
         "args": {"workflow": {"steps": FULFILL}, "checkpoint_policy": {"every": 3, "write": "after_effect"}}},
        {"name": "at-most-once every 2",
         "args": {"workflow": {"steps": FULFILL}, "checkpoint_policy": {"every": 2, "write": "before_effect"}}},
        {"name": "no checkpoints at all",
         "args": {"workflow": {"steps": ORDER}, "checkpoint_policy": {"every": 5, "write": "after_effect"}}},
        {"name": "single step",
         "args": {"workflow": {"steps": [step("charge_card", True, None, "ch_001", "ch_002")]},
                  "checkpoint_policy": {"every": 1, "write": "after_effect"}}},
        {"name": "read-only workflow",
         "args": {"workflow": {"steps": [step("search_docs", False, None, ["doc_4", "doc_9"]),
                                         step("answer", False, None, "Reset it from Settings.", "Go to Settings > Reset.")]},
                  "checkpoint_policy": {"every": 1, "write": "after_effect"}}},
        {"name": "eight step onboarding",
         "args": {"workflow": {"steps": ONBOARD}, "checkpoint_policy": {"every": 3, "write": "after_effect"}}},
        {"name": "eight step onboarding at-most-once",
         "args": {"workflow": {"steps": ONBOARD}, "checkpoint_policy": {"every": 3, "write": "before_effect"}}},
    ]
