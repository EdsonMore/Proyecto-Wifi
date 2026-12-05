from app.notifications import compute_transitions, format_message


def test_no_notification_when_state_is_unchanged():
    assert compute_transitions(previous={"alerts": ["internet_down"]}, current={"alerts": ["internet_down"]}) == []


def test_new_alert_produces_raised_event():
    events = compute_transitions(previous={"alerts": []}, current={"alerts": ["internet_down"]})
    assert events == [("raised", "internet_down")]


def test_cleared_alert_produces_resolved_event():
    events = compute_transitions(previous={"alerts": ["internet_down"]}, current={"alerts": []})
    assert events == [("resolved", "internet_down")]


def test_message_names_site_and_event():
    text = format_message("Sede Central", "raised", "internet_down")
    assert "Sede Central" in text and "Internet" in text
