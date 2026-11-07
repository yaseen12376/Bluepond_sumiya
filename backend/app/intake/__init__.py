"""Readers for files that are not PDFs or images: emails (.eml), spreadsheets (.xlsx, .csv) and Word files (.docx).
Each one produces a reading copy (a PDF with a text layer) so the viewer, citations and extraction treat it like a PDF;
app.services.intake decides what a file is and files it into the claim."""
