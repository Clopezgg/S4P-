def test_notification_preferences_are_private_persistent_and_disable_feed(client, db_session):
    from tests.helpers import create_user_with_role, login_admin, login_as

    login_admin(client)
    initial = client.get("/api/notifications/preferences")
    assert initial.status_code == 200, initial.text
    assert initial.json() == {
        "inAppEnabled": True,
        "taskRemindersEnabled": True,
        "obligationRemindersEnabled": True,
        "reminderDays": 7,
    }
    saved = client.put("/api/notifications/preferences", json={
        "inAppEnabled": False,
        "taskRemindersEnabled": True,
        "obligationRemindersEnabled": False,
        "reminderDays": 15,
    })
    assert saved.status_code == 200, saved.text
    assert saved.json()["reminderDays"] == 15
    assert client.get("/api/notifications").json() == []

    create_user_with_role(db_session, email="notification-private@example.com", role_name="Administrator")
    db_session.commit()
    login_as(client, email="notification-private@example.com")
    assert client.get("/api/notifications/preferences").json()["inAppEnabled"] is True
