from dataclasses import dataclass, field

from agents import RunContextWrapper, function_tool

from app.book.catalog import (
    lookup_catalog_product,
    search_catalog,
)
from app.book.tool_schemas import CatalogSearchResult
from app.core.exceptions import CatalogToolError
from app.db.session import Database

from pydantic import Field
from typing import Annotated

MAX_CATALOG_CALLS = 2
CatalogQuery = Annotated[
    str,
    Field(min_length=1, max_length=80),
]


@dataclass
class AssistantContext:
    """Store shared state and dependencies for an assistant execution.

    Attributes:
        database: Database instance used to access catalog information.
        catalog_calls: Number of catalog tool calls performed during the
            current assistant execution.
        catalog_results: Catalog search results collected during the
            current assistant execution.
    """

    database: Database
    catalog_calls: int = 0
    catalog_results: list[CatalogSearchResult] = field(
        default_factory=list,
    )


def _take_catalog_call(state: AssistantContext) -> None:
    """Register a catalog tool call while enforcing the execution limit.

    Args:
        state: Assistant execution context containing the current
            catalog call count.

    Raises:
        CatalogToolError: If the maximum number of catalog calls has
            already been reached.
    """
    if state.catalog_calls >= MAX_CATALOG_CALLS:
        raise CatalogToolError("Catalog tool call limit reached")

    state.catalog_calls += 1


@function_tool(failure_error_function=None)
async def search_books(
    context: RunContextWrapper[AssistantContext],
    query: CatalogQuery,
) -> str:
    """Search the book catalog using the provided query.

    Retrieves matching catalog entries, stores the search result in the
    assistant execution context, and returns the result as a JSON string.

    Args:
        context: Wrapper providing access to the assistant execution
            context and its shared state.
        query: Search term used to find matching books in the catalog.

    Returns:
        str: Catalog search result serialized as a JSON string.

    Raises:
        CatalogToolError: If the maximum number of catalog calls has
            already been reached.
        Exception: If the catalog search operation fails.
    """
    state = context.context
    _take_catalog_call(state)

    result = await search_catalog(
        database=state.database,
        query=query,
    )

    state.catalog_results.append(result)
    return result.model_dump_json()


@function_tool(failure_error_function=None)
async def get_product_by_id(
    context: RunContextWrapper[AssistantContext],
    product_id: int,
) -> str:
    """Look up one active product by its exact numeric ID.

    Args:
        product_id: An ID explicitly supplied by the user or obtained
            from a previous catalog result. Never invent an ID.

    An empty products list means no active product matched that ID.
    Stock is a snapshot and does not constitute a reservation.
    """
    state = context.context
    _take_catalog_call(state)

    result = await lookup_catalog_product(
        database=state.database,
        product_id=product_id,
    )

    state.catalog_results.append(result)
    return result.model_dump_json()
