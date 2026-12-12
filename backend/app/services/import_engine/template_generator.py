import io
import csv
from typing import Tuple
import openpyxl
from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
from fastapi import HTTPException

from app.services.import_engine.module_registry import get_module


class ImportTemplateGenerator:
    """Generates downloadable Excel and CSV import templates matching official schemas."""

    @classmethod
    def generate_csv(cls, module_id: str) -> str:
        mod = get_module(module_id)
        if not mod:
            raise HTTPException(status_code=404, detail=f"Module '{module_id}' not found.")

        output = io.StringIO()
        writer = csv.writer(output)

        # Header row
        headers = [f.name for f in mod.fields]
        writer.writerow(headers)

        # Sample row
        sample_row = [str(mod.sample_data.get(f.name, "")) for f in mod.fields]
        writer.writerow(sample_row)

        return output.getvalue()

    @classmethod
    def generate_xlsx(cls, module_id: str) -> bytes:
        mod = get_module(module_id)
        if not mod:
            raise HTTPException(status_code=404, detail=f"Module '{module_id}' not found.")

        wb = openpyxl.Workbook()
        ws = wb.active
        ws.title = mod.label[:31]  # Excel tab name 31 char limit

        # Colors & Styles
        header_fill = PatternFill(start_color="1E3A8A", end_color="1E3A8A", fill_type="solid")  # Navy Blue
        header_font = Font(name="Segoe UI", size=11, bold=True, color="FFFFFF")
        req_font = Font(name="Segoe UI", size=11, bold=True, color="FDE047")  # Yellow for required
        thin_border = Border(
            left=Side(style="thin", color="CBD5E1"),
            right=Side(style="thin", color="CBD5E1"),
            top=Side(style="thin", color="CBD5E1"),
            bottom=Side(style="thin", color="CBD5E1"),
        )
        sample_font = Font(name="Segoe UI", size=10, italic=False, color="1E293B")
        sample_fill = PatternFill(start_color="F8FAFC", end_color="F8FAFC", fill_type="solid")

        # 1. Header row
        for col_idx, f in enumerate(mod.fields, start=1):
            cell = ws.cell(row=1, column=col_idx)
            cell.value = f"{f.name} *" if f.required else f.name
            cell.fill = header_fill
            cell.font = req_font if f.required else header_font
            cell.alignment = Alignment(horizontal="center", vertical="center")
            cell.border = thin_border

        # 2. Sample Data row
        for col_idx, f in enumerate(mod.fields, start=1):
            cell = ws.cell(row=2, column=col_idx)
            val = mod.sample_data.get(f.name, "")
            cell.value = str(val) if val is not None else ""
            cell.font = sample_font
            cell.fill = sample_fill
            cell.border = thin_border
            cell.alignment = Alignment(horizontal="left", vertical="center")

        # Auto-adjust column widths
        for col in ws.columns:
            max_len = 0
            col_letter = col[0].column_letter
            for cell in col:
                val_str = str(cell.value or "")
                if len(val_str) > max_len:
                    max_len = len(val_str)
            ws.column_dimensions[col_letter].width = max(max_len + 5, 14)

        ws.row_dimensions[1].height = 26
        ws.row_dimensions[2].height = 22

        output = io.BytesIO()
        wb.save(output)
        wb.close()
        return output.getvalue()
