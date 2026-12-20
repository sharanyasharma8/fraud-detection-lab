def decision_for(score):
    if score >= 80:
        return "block"
    if score >= 60:
        return "hold"
    if score >= 30:
        return "review"
    return "allow"


def apply_policy(detection):
    decision = decision_for(detection["score"])
    controls = detection["controls"][:2] if decision != "allow" else []
    if decision == "block":
        action = "Block the transaction and send the account for investigation."
    elif decision == "hold":
        action = "Hold the transaction or reward and send it for investigation."
    elif decision == "review":
        action = "Queue the activity for review and apply the listed controls."
    else:
        action = "Allow the activity without additional friction."

    return {
        **detection,
        "decision": decision,
        "controls": controls,
        "action": action,
    }
