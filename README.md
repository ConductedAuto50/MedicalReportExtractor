# Medical Report Extraction - Setup Instructions

## Prerequisites

- Python 3.7 or higher
- Tesseract OCR
- pip (Python package manager)

The steps given below are to be run on Linux.

## Installation Steps

### 1. Install Tesseract OCR

```bash
sudo apt-get update
sudo apt-get install tesseract-ocr
```

### 2. Install Python Dependencies

```bash
pip install -r requirements.txt
```

### 3. Run the Application

```bash
python app.py
```

The Flask server will start on `http://localhost:5000`

### 4. Open the Frontend

Open `index.html` in your web browser to access the medical report extraction interface.

## Usage

1. Click on "Choose File" or drag and drop a PDF medical report
2. Click "Extract Data" to process the report
3. View the extracted patient information and test results
4. Download the results as JSON if needed
