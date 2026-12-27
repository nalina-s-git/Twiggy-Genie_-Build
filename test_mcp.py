
import asyncio
from getpass import getpass

import httpx2
from mcp import ClientSession
from mcp.client.streamable_http import streamable_http_client


def get_tool_text(result):
    return "\n".join(
        item.text
        for item in result.content
        if hasattr(item, "text")
    )


async def main():
    token = getpass("Enter your fresh bearer token: ")

    async with httpx2.AsyncClient(
        headers={"Authorization": f"Bearer {token}"},
        timeout=30.0
    ) as http_client:

        async with streamable_http_client(
            "http://127.0.0.1:8000/mcp/",
            http_client=http_client,
            terminate_on_close=False
        ) as (read_stream, write_stream):

            async with ClientSession(read_stream, write_stream) as session:
                await session.initialize()

                # TEST 1: Closed restaurant protection
                print("\n--- TEST 1: Closed Restaurant Protection ---")

                result = await session.call_tool(
                    "add_to_cart",
                    {"dish_id": "D1278", "quantity": 1}
                )

                output = get_tool_text(result)
                print(output)

                if "currently closed" in output.lower():
                    print("\nCLOSED RESTAURANT TEST PASSED!")
                else:
                    raise AssertionError(
                        "Closed restaurant protection was not confirmed: "
                        + output
                    )

                # TEST 2: Invalid confirmation ID
                print("\n--- TEST 2: Add safe dish to cart ---")

                result = await session.call_tool(
                    "add_to_cart",
                    {"dish_id": "D0001", "quantity": 1}
                )

                output = get_tool_text(result)
                print(output)

                if result.is_error or "success" in output.lower() and "false" in output.lower():
                    print("TEST STOPPED: Add to cart failed.")
                    return

                print("\n--- TEST 3: Use fake confirmation ID ---")

                fake_confirmation_id = (
                    "00000000-0000-0000-0000-000000000000"
                )

                result = await session.call_tool(
                    "place_order",
                    {
                        "confirmation_id": fake_confirmation_id,
                        "explicit_confirmation": True
                    }
                )

                confirmation_output = get_tool_text(result)
                print(confirmation_output)

                normalized = "".join(
                    confirmation_output.lower().split()
                )

                rejected = (
                    result.is_error
                    or "invalid confirmation id" in confirmation_output.lower()
                    or '"success":false' in normalized
                )

                if rejected:
                    print("\nINVALID CONFIRMATION TEST PASSED!")
                else:
                    raise AssertionError(
                        "Fake confirmation was not rejected: "
                        + confirmation_output
                    )


if __name__ == "__main__":
    asyncio.run(main())
