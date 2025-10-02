from flask import Flask, request, jsonify
from flask_cors import CORS
import json
from PIL import Image
import pdf2image
import pytesseract
import pandas as pd
import os
import tempfile

app = Flask(__name__)
CORS(app)  # Enable CORS for frontend

def ocr_image(image_path):
    img = Image.open(image_path)
    data = pytesseract.image_to_data(img, output_type=pytesseract.Output.DATAFRAME)
    return data

def get_patient_data(data):
    """Extract patient information from header section (top < 550)."""
    data = data[data['text'].notna() & (data['text'].str.strip() != '')]
    data = data[data['level'] == 5]
    data = data[data['top'] < 550]
    data = data.sort_values(by=['top', 'left'])
    
    row_tolerance = 15
    rows = []
    current_row = []
    current_top = None
    
    for _, word in data.iterrows():
        if current_top is None:
            current_top = word['top']
        
        if abs(word['top'] - current_top) <= row_tolerance:
            current_row.append((word['left'], word['text'], word['width'], word['top']))
        else:
            rows.append(current_row)
            current_row = [(word['left'], word['text'], word['width'], word['top'])]
            current_top = word['top']
    
    if current_row:
        rows.append(current_row)
    
    patient_info = {}
    target_fields = {
        'name': ['name'],
        'age': ['age'],
        'gender': ['gender'],
        'id': ['id', 'pt']
    }
    
    for row in rows:
        row_sorted = sorted(row, key=lambda x: x[0])
        artifacts = [':', '_', '-', '|']
        row_filtered = [(left, text, width, top) for left, text, width, top in row_sorted 
                       if text.strip() not in artifacts and not all(c in ':_-| ' for c in text)]
        
        for i, (left, text, width, top) in enumerate(row_filtered):
            text_lower = text.lower()
            
            for field_name, keywords in target_fields.items():
                if any(keyword in text_lower for keyword in keywords):
                    if i + 1 < len(row_filtered):
                        key_right = left + width
                        value_words = []
                        
                        for j in range(i + 1, len(row_filtered)):
                            next_left, next_text, next_width, next_top = row_filtered[j]
                            
                            if not value_words:
                                gap_from_key = next_left - key_right
                                if gap_from_key > 150:
                                    break
                                value_words.append(next_text)
                                current_right = next_left + next_width
                            else:
                                gap = next_left - current_right
                                next_text_lower = next_text.lower()
                                is_keyword = any(
                                    any(kw in next_text_lower for kw in kws) 
                                    for kws in target_fields.values()
                                )
                                
                                if is_keyword or gap > 80:
                                    break
                                    
                                value_words.append(next_text)
                                current_right = next_left + next_width
                        
                        if value_words:
                            value = ' '.join(value_words).strip()
                            
                            if field_name == 'name' and 'name' not in patient_info:
                                patient_info['name'] = value
                            elif field_name == 'age' and 'age' not in patient_info:
                                patient_info['age'] = value
                            elif field_name == 'gender' and 'gender' not in patient_info:
                                patient_info['gender'] = value
                            elif field_name == 'id' and 'id' not in patient_info:
                                patient_info['id'] = value
    
    return patient_info

def get_table(data):
    """Extract tabular test data."""
    data = data[data['text'].notna() & (data['text'].str.strip() != '')]
    data = data[data['level'] == 5]
    data = data[(data['top'] >= 550) & (data['top'] <= 2100)]
    data = data.sort_values(by=['top', 'left'])
    
    unit_left_position = None
    unit_tolerance = 10
    
    for _, word in data.iterrows():
        if word['text'].lower() in ['unit', 'units']:
            unit_left_position = word['left']
            break
    
    row_tolerance = 10
    rows = []
    current_row = []
    current_top = None
    
    for _, word in data.iterrows():
        if current_top is None:
            current_top = word['top']
        
        if abs(word['top'] - current_top) <= row_tolerance:
            current_row.append((word['left'], word['text'], word['width']))
        else:
            rows.append(current_row)
            current_row = [(word['left'], word['text'], word['width'])]
            current_top = word['top']
    
    if current_row:
        rows.append(current_row)
    
    filtered_rows = []
    if unit_left_position is not None:
        for row in rows:
            has_unit_column_text = any(
                abs(left_pos - unit_left_position) <= unit_tolerance 
                for left_pos, text, width in row
            )
            if has_unit_column_text:
                filtered_rows.append(row)
    else:
        filtered_rows = rows
    
    all_left_positions = set()
    for row in filtered_rows:
        for left_pos, text, width in row:
            all_left_positions.add(left_pos)
    
    column_tolerance = 40
    sorted_positions = sorted(all_left_positions)
    
    column_groups = []
    for pos in sorted_positions:
        added_to_group = False
        for group in column_groups:
            if any(abs(pos - existing_pos) <= column_tolerance for existing_pos in group):
                group.append(pos)
                added_to_group = True
                break
        
        if not added_to_group:
            column_groups.append([pos])
    
    column_positions = [sum(group) / len(group) for group in column_groups]
    column_positions.sort()
    
    table = []
    
    for row in filtered_rows:
        table_row = [''] * len(column_positions)
        
        for left_pos, text, width in row:
            closest_col_idx = 0
            min_distance = abs(left_pos - column_positions[0])
            
            for i, col_pos in enumerate(column_positions):
                distance = abs(left_pos - col_pos)
                if distance < min_distance:
                    min_distance = distance
                    closest_col_idx = i
            
            if table_row[closest_col_idx]:
                existing_words = []
                for other_left, other_text, other_width in row:
                    other_distance = abs(other_left - column_positions[closest_col_idx])
                    if other_distance <= min_distance + 5:
                        existing_words.append((other_left, other_text, other_width))
                
                should_concatenate = False
                for other_left, other_text, other_width in existing_words:
                    if other_text in table_row[closest_col_idx]:
                        word1_right = left_pos + width
                        word2_right = other_left + other_width
                        if (word1_right >= other_left - 10) and (word2_right >= left_pos - 10):
                            should_concatenate = True
                            break
                
                if should_concatenate:
                    table_row[closest_col_idx] += ' ' + text
                else:
                    table_row[closest_col_idx] = text
            else:
                table_row[closest_col_idx] = text
        
        table.append(table_row)
    
    column_names = [f'Col_{int(pos)}' for pos in column_positions]
    df = pd.DataFrame(table, columns=column_names)
    return df

def process_table_to_dict(df):
    """Convert DataFrame to list of test dictionaries."""
    if df.empty:
        return []
    
    column_list = df.columns.tolist()
    results_col_idx = None
    unit_col_idx = None
    
    for idx, col in enumerate(column_list):
        header_value = str(df.iloc[0][col]).upper() if len(df) > 0 else ""
        if 'RESULT' in header_value or 'OBSERVED' in header_value:
            results_col_idx = idx
        elif 'UNIT' in header_value:
            unit_col_idx = idx
    
    if results_col_idx is None or unit_col_idx is None:
        return []
    
    tests = []
    for idx in range(1, len(df)):
        row = df.iloc[idx]
        
        name_parts = []
        for col_idx in range(results_col_idx):
            col_name = column_list[col_idx]
            value = str(row[col_name]).strip()
            if value and value != 'nan' and value != '':
                name_parts.append(value)
        
        test_name = ' '.join(name_parts)
        
        if not test_name:
            continue
        
        result_value = str(row[column_list[results_col_idx]]).strip()
        result_value = result_value if result_value != 'nan' and result_value != '' else None
        
        unit_value = str(row[column_list[unit_col_idx]]).strip()
        unit_value = unit_value if unit_value != 'nan' and unit_value != '' else None
        
        remarks_parts = []
        for col_idx in range(unit_col_idx + 1, len(column_list)):
            col_name = column_list[col_idx]
            value = str(row[col_name]).strip()
            if value and value != 'nan' and value != '':
                remarks_parts.append(value)
        
        remarks = ' '.join(remarks_parts) if remarks_parts else None
        
        # Filter: result must contain at least one digit
        if result_value and any(char.isdigit() for char in result_value):
            test_dict = {
                'test_name': test_name,
                'result': result_value,
                'unit': unit_value,
                'remarks': remarks
            }
            
            tests.append(test_dict)
    
    return tests

@app.route('/extract', methods=['POST'])
def extract_report():
    if 'file' not in request.files:
        return jsonify({'error': 'No file uploaded'}), 400
    
    file = request.files['file']
    
    if file.filename == '':
        return jsonify({'error': 'No file selected'}), 400
    
    if not file.filename.endswith('.pdf'):
        return jsonify({'error': 'Only PDF files are supported'}), 400
    
    try:
        # Clear images folder before processing
        images_dir = 'images'
        if os.path.exists(images_dir):
            for file_name in os.listdir(images_dir):
                file_path = os.path.join(images_dir, file_name)
                if os.path.isfile(file_path):
                    os.remove(file_path)
        else:
            os.makedirs(images_dir)
        
        # Create temporary directory for processing
        with tempfile.TemporaryDirectory() as temp_dir:
            # Save uploaded PDF
            pdf_path = os.path.join(temp_dir, 'uploaded.pdf')
            file.save(pdf_path)
            
            # Convert PDF to images (all pages)
            images = pdf2image.convert_from_path(pdf_path)
            
            # Extract patient data from first page only
            first_image_path = os.path.join(temp_dir, 'page_1.png')
            images[0].save(first_image_path, 'PNG')
            ocr_result_first = ocr_image(first_image_path)
            patient_data = get_patient_data(ocr_result_first)
            
            # Extract test data from all pages
            all_tests = []
            for i, image in enumerate(images, start=1):
                image_path = os.path.join(temp_dir, f'page_{i}.png')
                image.save(image_path, 'PNG')
                
                # Perform OCR
                ocr_result = ocr_image(image_path)
                
                # Extract test table from this page
                df = get_table(ocr_result)
                tests_dict = process_table_to_dict(df)
                
                # Add tests from this page
                if tests_dict:
                    all_tests.extend(tests_dict)
            
            # Combine results
            output = {
                'patient_data': patient_data,
                'tests': all_tests
            }
            
            return jsonify(output)
    
    except Exception as e:
        return jsonify({'error': str(e)}), 500

if __name__ == '__main__':
    app.run(debug=True, port=5000)
