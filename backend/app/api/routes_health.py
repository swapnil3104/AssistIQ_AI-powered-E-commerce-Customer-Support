from fastapi import APIRouter

router = APIRouter(tags=["health"])


@router.get("/health", tags=["health"])
async def health_check():
    """Health check endpoint."""
    return {"status": "healthy", "service": "SupportRAG AI Backend"}