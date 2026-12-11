import io
import csv
from typing import List, Dict, Tuple, Any
import openpyxl
from fastapi import HTTPException


class FileParsingError(Exception):
    pass


class ImportFileParser:
    """Robust parser for CSV, TSV, and XLSX spreadsheet files."""

    MAX_FILE_SIZE_BYTES = 25 * 1024 * 1024  # 25 MB limit
    MAX_ROWS = 25000

    @classmethod
    def parse_file(
        cls, file_bytes: bytes, filename: str, max_rows: int = MAX_ROWS
    ) -> Tuple[str, List[str], List[Dict[str, Any]]]:
        """
        Parses uploaded file bytes.
        Returns:
            (file_format, headers, rows) where rows is a list of dicts mapping header -> cell_value_str.
        """
        if not file_bytes:
            raise HTTPException(status_code=400, detail="Uploaded file is empty.")

        if len(file_bytes) > cls.MAX_FILE_SIZE_BYTES:
            raise HTTPException(
                status_code=400,
                detail=f"File exceeds maximum allowed size of {cls.MAX_FILE_SIZE_BYTES // (1024 * 1024)}MB.",
            )

        lower_name = filename.lower()
        if lower_name.endswith(".csv"):
            fmt = "csv"
            headers, rows = cls._parse_csv_or_tsv(file_bytes, delimiter=None, max_rows=max_rows)
        elif lower_name.endswith(".tsv"):
            fmt = "tsv"
            headers, rows = cls._parse_csv_or_tsv(file_bytes, delimiter="\t", max_rows=max_rows)
        elif lower_name.endswith(".xlsx"):
            fmt = "xlsx"
            headers, rows = cls._parse_xlsx(file_bytes, max_rows=max_rows)
        elif lower_name.endswith(".xls"):
            raise HTTPException(
                status_code=400,
                detail="Legacy binary .xls format is not supported for security and integrity reasons. Please save your file as modern .xlsx or .csv.",
            )
        else:
            raise HTTPException(
                status_code=400,
                detail=f"Unsupported file format '{filename}'. Allowed formats: .csv, .tsv, .xlsx",
            )

        if not headers:
            raise HTTPException(status_code=400, detail="No valid header row detected in the uploaded file.")

        return fmt, headers, rows

    @classmethod
    def _parse_csv_or_tsv(
        cls, file_bytes: bytes, delimiter: str | None = None, max_rows: int = MAX_ROWS
    ) -> Tuple[List[str], List[Dict[str, Any]]]:
        # Attempt text decoding across common encodings
        text_content = None
        for enc in ["utf-8-sig", "utf-8", "latin-1", "cp1252"]:
            try:
                text_content = file_bytes.decode(enc)
                break
            except (UnicodeDecodeError, LookupError):
                continue

        if text_content is None:
            raise HTTPException(status_code=400, detail="Unable to decode file text. Please ensure valid UTF-8 encoding.")

        lines = [line for line in text_content.splitlines() if line.strip()]
        if not lines:
            return [], []

        # Sniff delimiter if not explicitly provided
        if delimiter is None:
            first_line = lines[0]
            delims = [",", "\t", ";", "|"]
            counts = {d: first_line.count(d) for d in delims}
            delimiter = max(counts, key=counts.get)
            if counts[delimiter] == 0:
                delimiter = ","

        reader = csv.reader(lines, delimiter=delimiter)
        raw_rows = list(reader)
        if not raw_rows:
            return [], []

        headers = [h.strip() for h in raw_rows[0] if h.strip()]
        if not headers:
            return [], []

        rows: List[Dict[str, Any]] = []
        for row_idx, row in enumerate(raw_rows[1:], start=2):
            if row_idx > max_rows:
                break
            # Skip completely blank lines
            if not any(cell.strip() for cell in row):
                continue
            
            row_dict = {}
            for col_idx, h in enumerate(headers):
                val = row[col_idx].strip() if col_idx < len(row) else ""
                row_dict[h] = val
            rows.append(row_dict)

        return headers, rows

    @classmethod
    def _parse_xlsx(
        cls, file_bytes: bytes, max_rows: int = MAX_ROWS
    ) -> Tuple[List[str], List[Dict[str, Any]]]:
        try:
            wb = openpyxl.load_workbook(io.BytesIO(file_bytes), data_only=True, read_only=True)
        except Exception as e:
            raise HTTPException(status_code=400, detail=f"Failed to parse Excel workbook: {str(e)}")

        sheet = wb.active
        if sheet is None:
            raise HTTPException(status_code=400, detail="Excel workbook has no active sheet.")

        headers: List[str] = []
        rows: List[Dict[str, Any]] = []

        row_generator = sheet.iter_rows(values_only=True)
        try:
            first_row = next(row_generator, None)
        except Exception as e:
            raise HTTPException(status_code=400, detail=f"Error reading rows from Excel workbook: {str(e)}")

        if not first_row:
            return [], []

        # Extract headers from first non-empty row
        headers = [str(cell).strip() for cell in first_row if cell is not None and str(cell).strip()]
        num_cols = len(headers)
        if num_cols == 0:
            return [], []

        for row_idx, row_values in enumerate(row_generator, start=2):
            if row_idx > max_rows:
                break
            if not row_values or not any(v is not None and str(v).strip() for v in row_values):
                continue

            row_dict = {}
            for col_idx, h in enumerate(headers):
                cell_val = row_values[col_idx] if col_idx < len(row_values) else None
                if cell_val is None:
                    row_dict[h] = ""
                elif hasattr(cell_val, "strftime"):
                    row_dict[h] = cell_val.strftime("%Y-%m-%d")
                else:
                    row_dict[h] = str(cell_val).strip()
            rows.append(row_dict)

        wb.close()
        return headers, rows
