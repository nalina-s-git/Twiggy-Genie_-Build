from collections import defaultdict


# Store conversation history separately for each user.
conversations = defaultdict(list)

# Store pending order confirmation details separately for each user.
pending_confirmations = {}


def get_conversation(user_id: str) -> list:
    return conversations[user_id]


def add_message(user_id: str, role: str, content: str):
    conversations[user_id].append({
        "role": role,
        "content": content
    })


def clear_conversation(user_id: str):
    conversations[user_id] = []


def set_pending_confirmation(
    user_id: str,
    confirmation_id: str,
    is_high_value: bool = False
):
    pending_confirmations[user_id] = {
        "confirmation_id": confirmation_id,
        "is_high_value": is_high_value,
        "high_value_confirmed": False
    }

    print(
        "PENDING CONFIRMATION SAVED:",
        user_id,
        confirmation_id
    )


def get_pending_confirmation(user_id: str):
    confirmation = pending_confirmations.get(user_id)

    print(
        "PENDING CONFIRMATION LOOKUP:",
        user_id,
        "FOUND" if confirmation else "NOT FOUND"
    )

    return confirmation


def mark_high_value_confirmed(user_id: str):
    confirmation = pending_confirmations.get(user_id)

    if confirmation:
        confirmation["high_value_confirmed"] = True

        print(
            "HIGH VALUE CONFIRMATION MARKED:",
            user_id
        )


def clear_pending_confirmation(user_id: str):
    pending_confirmations.pop(user_id, None)

    print(
        "PENDING CONFIRMATION CLEARED:",
        user_id
    )