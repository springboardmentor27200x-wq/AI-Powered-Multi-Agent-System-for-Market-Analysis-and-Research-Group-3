
from io import BytesIO
import re

from fastapi import APIRouter, HTTPException
from fastapi.responses import StreamingResponse

from app.services.pdf_service import generate_research_pdf


router = APIRouter(
    prefix="/api/research",
    tags=["PDF Reports"],
)


@router.post("/pdf")
def download_research_pdf(research_data: dict):
    """
    Generate and download a PDF from research report data.
    """

    try:
        pdf_bytes = generate_research_pdf(research_data)

        symbol = (
            research_data.get("symbol")
            or research_data.get("report", {}).get("symbol")
            or "stock"
        )

        # Keep the filename safe.
        safe_symbol = re.sub(
            r"[^A-Za-z0-9_-]",
            "",
            str(symbol).upper(),
        ) or "STOCK"

        filename = f"{safe_symbol}_Research_Report.pdf"

        return StreamingResponse(
            BytesIO(pdf_bytes),
            media_type="application/pdf",
            headers={
                "Content-Disposition": (
                    f'attachment; filename="{filename}"'
                )
            },
        )

    except ValueError as error:
        raise HTTPException(
            status_code=400,
            detail=str(error),
        )

    except Exception as error:
        raise HTTPException(
            status_code=500,
            detail=f"PDF generation failed: {str(error)}",
        )
