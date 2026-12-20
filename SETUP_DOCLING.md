# Read lectures with Docling

Open Jarvis Settings and choose **Lectures folder**. Keep your courses in separate folders if their lecture numbers overlap. Ask “Explain lecture 6 of Hydrology” or “اشرح محاضرة ٦ من Hydrology”. Jarvis uses the lecture file on your computer and cites the slide, page, sheet or Word heading it used.

Jarvis can already read these files using the Office and PDF packages available in its Python environment. Docling is an optional reader that helps preserve document layout and tables.

When you have internet and want to add Docling, double-click **SETUP_DOCLING.bat** in the installed Jarvis folder. It installs Docling into Jarvis’s Python and downloads models to `data/models/docling`. The packages and models can take several hundred megabytes or more, depending on the packages already present. The setup window prints the model-file size added and reads a tiny generated PDF. Wait for **Docling ready**.

Once setup succeeds, open Jarvis as usual. Lecture conversion uses Docling only with local model files. It starts with OCR off and only attempts OCR on pages without a text layer when the local OCR files are present. Jarvis falls back to the other local readers if the Docling conversion fails. Refreshing the Knowledge index also refreshes its lecture cache when the reader changes.
