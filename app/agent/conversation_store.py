import logging
logger = logging.getLogger(__name__)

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
    confirmation,
    is_high_value: bool = False
):
    if not user_id:
        raise ValueError("User ID is required")

    if isinstance(confirmation, dict):
        confirmation_id = confirmation.get("confirmation_id")
        high_value = bool(confirmation.get("high_value", is_high_value))
        preview = confirmation.get("preview")
        created_at = confirmation.get("created_at")
        high_value_confirmed = bool(
            confirmation.get("high_value_confirmed", False)
        )
    else:
        confirmation_id = confirmation
        high_value = bool(is_high_value)
        preview = None
        created_at = None
        high_value_confirmed = False

    if not isinstance(confirmation_id, str) or not confirmation_id:
        raise ValueError("Valid confirmation ID is required")

    pending_confirmations[user_id] = {
        "confirmation_id": confirmation_id,
        "preview": preview,
        "high_value": high_value,
        "is_high_value": high_value,
        "high_value_confirmed": high_value_confirmed,
        "created_at": created_at
    }

    logger.debug("diagnostic_event_redacted")


def get_pending_confirmation(user_id: str):
    confirmation = pending_confirmations.get(user_id)

    logger.debug("diagnostic_event_redacted")

    return confirmation


def mark_high_value_confirmed(user_id: str):
    confirmation = pending_confirmations.get(user_id)

    if confirmation:
        confirmation["high_value_confirmed"] = True

        logger.debug("diagnostic_event_redacted")


def clear_pending_confirmation(user_id: str):
    pending_confirmations.pop(user_id, None)

    logger.debug("diagnostic_event_redacted")
