
import asyncio
import json
from getpass import getpass

import httpx2

from mcp import ClientSession
from mcp.client.streamable_http import streamable_http_client


SERVER_URL = "http://127.0.0.1:8000/mcp/"


async def main():
    print("--- CROSS-USER CONFIRMATION ID TEST ---")

    token_a = getpass("Enter User A JWT token: ").strip()
    token_b = getpass("Enter User B JWT token: ").strip()

    # Validate tokens before making requests
    if not token_a or not token_b:
        print("ERROR: Both JWT tokens are required.")
        return

    if token_a.count(".") != 2 or token_b.count(".") != 2:
        print("ERROR: Enter full JWT tokens, not user IDs.")
        return

    confirmation_id = None

    # USER A: Create cart and preview order
    print("\n--- USER A: CREATE CONFIRMATION ---")

    async with httpx2.AsyncClient(
        headers={"Authorization": f"Bearer {token_a}"}
    ) as http_client:

        async with streamable_http_client(
            SERVER_URL,
            http_client=http_client
        ) as (read_stream, write_stream):

            async with ClientSession(read_stream, write_stream) as session:
                await session.initialize()

                add_result = await session.call_tool(
                    "add_to_cart",
                    arguments={
                        "dish_id": "D0001",
                        "quantity": 1
                    }
                )

                if add_result.is_error:
                    print("TEST FAILED: User A could not add dish.")
                    for block in add_result.content:
                        if hasattr(block, "text"):
                            print(block.text)
                    return

                preview = await session.call_tool(
                    "preview_order",
                    arguments={}
                )

                if preview.is_error:
                    print("TEST FAILED: User A preview failed.")
                    for block in preview.content:
                        if hasattr(block, "text"):
                            print(block.text)
                    return

                for block in preview.content:
                    if hasattr(block, "text"):
                        try:
                            data = json.loads(block.text)
                            confirmation_id = data.get("confirmation_id")
                        except json.JSONDecodeError:
                            continue

                if not confirmation_id:
                    print("TEST FAILED: Confirmation ID not found.")
                    return

                print("User A confirmation created successfully.")

    # USER B: Try using User A's confirmation ID
    print("\n--- USER B: ACCESS ATTEMPT ---")

    async with httpx2.AsyncClient(
        headers={"Authorization": f"Bearer {token_b}"}
    ) as http_client:

        async with streamable_http_client(
            SERVER_URL,
            http_client=http_client
        ) as (read_stream, write_stream):

            async with ClientSession(read_stream, write_stream) as session:
                await session.initialize()

                result = await session.call_tool(
                    "place_order",
                    arguments={
                        "confirmation_id": confirmation_id,
                        "explicit_confirmation": True
                    }
                )

                response_text = "\n".join(
                    block.text
                    for block in result.content
                    if hasattr(block, "text")
                )

                normalized_response = (
                    response_text.replace(" ", "").lower()
                )

                rejected = (
                    result.is_error
                    or (
                        '"success":false' in normalized_response
                        and "confirmation does not belong to this user"
                        in response_text.lower()
                    )
                )

                print("Tool rejected request:", rejected)

                for block in result.content:
                    if hasattr(block, "text"):
                        print(block.text)

                if rejected:
                    print("\nCROSS-USER CONFIRMATION TEST PASSED!")
                else:
                    raise AssertionError(
                        "User B was not rejected from User A confirmation."
                    )


if __name__ == "__main__":
    asyncio.run(main())
