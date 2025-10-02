import json
from PIL import Image
import pdf2image
import pytesseract
import pandas as pd
import os
import glob

PDF_PATH = "Reports/32187653_MRS. SATHYAVATHY.pdf"

def clear_images_folder():
    """Clear all files in the images folder before processing."""
    images_dir = "images"
    if os.path.exists(images_dir):
        for file_path in glob.glob(os.path.join(images_dir, "*")):
            if os.path.isfile(file_path):
                os.remove(file_path)
    else:
        os.makedirs(images_dir)

def save_images(pdf):
    images = pdf2image.convert_from_path(pdf)
    for i, image in enumerate(images):
        image.save(f"images/page_{i + 1}.png", "PNG")

def ocr_image(image_path):
    img = Image.open(image_path)
    data = pytesseract.image_to_data(img, output_type=pytesseract.Output.DATAFRAME)
    return data

def get_patient_data(data):
    """
    Extract patient information (name, age, gender, ID) from header section (top < 550).
    Uses left+width logic to properly concatenate words in same field without bleeding into next column.
    Ignores OCR artifacts like colons, underscores, or blanks.
    
    Args:
        data: OCR DataFrame output from pytesseract
    
    Returns:
        Dictionary with name, age, gender, and id fields
    """
    # Filter for header section only
    data = data[data['text'].notna() & (data['text'].str.strip() != '')]
    data = data[data['level'] == 5]
    data = data[data['top'] < 550]
    
    # Sort words top->bottom, left->right
    data = data.sort_values(by=['top', 'left'])
    
    # Group words into rows based on vertical position
    row_tolerance = 15  # pixels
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
    
    # Initialize patient info dictionary
    patient_info = {}
    
    # Keywords to search for (case-insensitive)
    target_fields = {
        'name': ['name'],
        'age': ['age'],
        'gender': ['gender'],
        'id': ['id', 'pt']  # Can match "Lab ID", "Pt. ID", etc.
    }
    
    # Process each row to find target fields
    for row in rows:
        # Sort words in row by left position
        row_sorted = sorted(row, key=lambda x: x[0])
        
        # Filter out OCR artifacts (colons, underscores, blanks, dashes)
        artifacts = [':', '_', '-', '|']
        row_filtered = [(left, text, width, top) for left, text, width, top in row_sorted 
                       if text.strip() not in artifacts and not all(c in ':_-| ' for c in text)]
        
        # Find keywords and extract values
        for i, (left, text, width, top) in enumerate(row_filtered):
            text_lower = text.lower()
            
            # Check if this word matches any target field
            for field_name, keywords in target_fields.items():
                if any(keyword in text_lower for keyword in keywords):
                    # Found a keyword, now collect the value based on left+width
                    # Skip to next word after the keyword
                    if i + 1 < len(row_filtered):
                        key_right = left + width
                        value_words = []
                        
                        # Start from the next word after keyword
                        for j in range(i + 1, len(row_filtered)):
                            next_left, next_text, next_width, next_top = row_filtered[j]
                            
                            # Check if we're still in the same field value
                            if not value_words:
                                # First word of value - check if it's close enough to the keyword
                                gap_from_key = next_left - key_right
                                if gap_from_key > 250:  # Too far from keyword, skip
                                    break
                                value_words.append(next_text)
                                current_right = next_left + next_width
                            else:
                                # Subsequent words - check gap from previous word
                                gap = next_left - current_right
                                
                                # Check if this word might be another keyword (stop if so)
                                next_text_lower = next_text.lower()
                                is_keyword = any(
                                    any(kw in next_text_lower for kw in kws) 
                                    for kws in target_fields.values()
                                )
                                
                                if is_keyword or gap > 80:  # Large gap or hit another keyword
                                    break
                                    
                                value_words.append(next_text)
                                current_right = next_left + next_width
                        
                        if value_words:
                            value = ' '.join(value_words).strip()
                            
                            # Store in appropriate field (only if not already set)
                            if field_name == 'name' and 'name' not in patient_info:
                                patient_info['name'] = value
                            elif field_name == 'age' and 'age' not in patient_info:
                                patient_info['age'] = value
                            elif field_name == 'gender' and 'gender' not in patient_info:
                                patient_info['gender'] = value
                            elif field_name == 'id' and 'id' not in patient_info:
                                patient_info['id'] = value
    
    print(f"Extracted patient data: {list(patient_info.keys())}")
    return patient_info

def get_table(data):
    data = data[data['text'].notna() & (data['text'].str.strip() != '')]

    # Optional: only keep word level
    data = data[data['level'] == 5]
    
    # Filter rows by top position 
    data = data[(data['top'] >= 550) & (data['top'] <= 2100)]

    # Sort words top->bottom, left->right
    data = data.sort_values(by=['top', 'left'])

    # Look for "unit" or "units" in the data and store the left value
    unit_left_position = None
    unit_tolerance = 10  # pixels tolerance for unit column detection
    
    for _, word in data.iterrows():
        if word['text'].lower() in ['unit', 'units']:
            unit_left_position = word['left']
            print(f"Found unit column at left position: {unit_left_position}")
            break
    
    # Define a tolerance for grouping words into the same row
    row_tolerance = 10  # pixels

    rows = []
    current_row = []
    current_top = None

    for _, word in data.iterrows():
        if current_top is None:
            current_top = word['top']
        
        # Check if word belongs to current row
        if abs(word['top'] - current_top) <= row_tolerance:
            current_row.append((word['left'], word['text'], word['width']))
        else:
            # Save previous row
            rows.append(current_row)
            current_row = [(word['left'], word['text'], word['width'])]
            current_top = word['top']

    # Add last row
    if current_row:
        rows.append(current_row)

    # Filter rows to only keep those that have text at the unit column position
    filtered_rows = []
    if unit_left_position is not None:
        for row in rows:
            # Check if this row has text near the unit column position
            has_unit_column_text = any(
                abs(left_pos - unit_left_position) <= unit_tolerance 
                for left_pos, text, width in row
            )
            if has_unit_column_text:
                filtered_rows.append(row)
        print(f"Filtered from {len(rows)} rows to {len(filtered_rows)} rows with unit column")
    else:
        print("No unit column found, keeping all rows")
        filtered_rows = rows

    # Identify all unique column positions across all rows
    all_left_positions = set()
    for row in filtered_rows:
        for left_pos, text, width in row:
            all_left_positions.add(left_pos)
    
    # Sort column positions and group nearby positions into same column
    column_tolerance = 40  # pixels tolerance for grouping into same column
    sorted_positions = sorted(all_left_positions)
    
    # Group similar left positions into columns
    column_groups = []
    for pos in sorted_positions:
        # Check if this position belongs to an existing column group
        added_to_group = False
        for group in column_groups:
            if any(abs(pos - existing_pos) <= column_tolerance for existing_pos in group):
                group.append(pos)
                added_to_group = True
                break
        
        if not added_to_group:
            column_groups.append([pos])
    
    # Calculate representative position for each column (average)
    column_positions = [sum(group) / len(group) for group in column_groups]
    column_positions.sort()
    
    print(f"Identified {len(column_positions)} columns at positions: {[int(pos) for pos in column_positions]}")
    
    # Build DataFrame with proper column alignment
    table = []
    
    for row in filtered_rows:
        # Create a row with empty cells for each column
        table_row = [''] * len(column_positions)
        
        # Assign each word to the appropriate column
        for left_pos, text, width in row:
            # Find the closest column for this word
            closest_col_idx = 0
            min_distance = abs(left_pos - column_positions[0])
            
            for i, col_pos in enumerate(column_positions):
                distance = abs(left_pos - col_pos)
                if distance < min_distance:
                    min_distance = distance
                    closest_col_idx = i
            
            # Check if this word overlaps with existing text in the same column
            # Two words should be concatenated only if they overlap horizontally
            if table_row[closest_col_idx]:
                # Get the existing text's position info from the row
                existing_words = []
                for other_left, other_text, other_width in row:
                    # Find words that were assigned to the same column
                    other_distance = abs(other_left - column_positions[closest_col_idx])
                    if other_distance <= min_distance + 5:  # small tolerance
                        existing_words.append((other_left, other_text, other_width))
                
                # Check if current word overlaps horizontally with any existing word in this column
                should_concatenate = False
                for other_left, other_text, other_width in existing_words:
                    if other_text in table_row[closest_col_idx]:
                        # Check horizontal overlap: word1_right >= word2_left and word2_right >= word1_left
                        word1_right = left_pos + width
                        word2_right = other_left + other_width
                        if (word1_right >= other_left - 10) and (word2_right >= left_pos - 10):  # 5px tolerance
                            should_concatenate = True
                            break
                
                if should_concatenate:
                    table_row[closest_col_idx] += ' ' + text
                else:
                    # Don't concatenate if they don't overlap - they're separate entries
                    table_row[closest_col_idx] = text
            else:
                table_row[closest_col_idx] = text
        
        table.append(table_row)
    
    # Create column names based on positions
    column_names = [f'Col_{int(pos)}' for pos in column_positions]
    
    df = pd.DataFrame(table, columns=column_names)
    pd.set_option('display.max_rows', 500)
    pd.set_option('display.max_columns', None)
    pd.set_option('display.width', None)
    return df

def process_table_to_dict(df):
    """
    Process the table DataFrame to merge name columns and convert to dictionary format.
    Merges everything left of RESULTS into test_name, and everything right of UNIT into remarks.
    
    Args:
        df: DataFrame output from get_table()
    
    Returns:
        list of dictionaries containing test information
    """
    if df.empty:
        return []
    
    column_list = df.columns.tolist()
    
    # Find RESULTS and UNIT column indices by looking at the first row (header row)
    results_col_idx = None
    unit_col_idx = None
    
    for idx, col in enumerate(column_list):
        header_value = str(df.iloc[0][col]).upper() if len(df) > 0 else ""
        if 'RESULT' in header_value or 'OBSERVED' in header_value:
            results_col_idx = idx
        elif 'UNIT' in header_value:
            unit_col_idx = idx
    
    if results_col_idx is None or unit_col_idx is None:
        print("Warning: Could not find RESULTS or UNIT columns")
        return []
    
    print(f"Found RESULTS at column index {results_col_idx}, UNIT at column index {unit_col_idx}")
    
    # Process each row (skip header row)
    tests = []
    for idx in range(1, len(df)):
        row = df.iloc[idx]
        
        # Merge everything left of RESULTS column into test_name
        name_parts = []
        for col_idx in range(results_col_idx):
            col_name = column_list[col_idx]
            value = str(row[col_name]).strip()
            if value and value != 'nan' and value != '':
                name_parts.append(value)
        
        test_name = ' '.join(name_parts)
        # Skip empty rows
        if not test_name:
            continue
        
        # Extract result value
        result_value = str(row[column_list[results_col_idx]]).strip()
        result_value = result_value if result_value != 'nan' and result_value != '' else None
        
        # Extract unit value
        unit_value = str(row[column_list[unit_col_idx]]).strip()
        unit_value = unit_value if unit_value != 'nan' and unit_value != '' else None
        
        # Merge everything right of UNIT column into remarks
        remarks_parts = []
        for col_idx in range(unit_col_idx + 1, len(column_list)):
            col_name = column_list[col_idx]
            value = str(row[col_name]).strip()
            if value and value != 'nan' and value != '':
                remarks_parts.append(value)
        
        remarks = ' '.join(remarks_parts) if remarks_parts else None
        
        # Filter: result must contain at least one digit
        if result_value and any(char.isdigit() for char in result_value):
            # Build test dictionary
            test_dict = {
                'test_name': test_name,
                'result': result_value,
                'unit': unit_value,
                'remarks': remarks
            }
            
            tests.append(test_dict)
    
    return tests

if __name__ == "__main__":
    # Clear images folder before processing
    clear_images_folder()
    
    # Convert PDF to images
    save_images(PDF_PATH)
    pd.set_option('display.max_rows', 500)
    
    # Extract patient data from first page
    ocr_result_first = ocr_image("images/page_1.png")
    patient_data = get_patient_data(ocr_result_first)
    
    # Extract test data from all pages
    all_tests = []
    image_files = sorted(glob.glob("images/page_*.png"))
    
    for image_file in image_files:
        print(f"Processing {image_file}...")
        ocr_result = ocr_image(image_file)
        df = get_table(ocr_result)
        tests_dict = process_table_to_dict(df)
        
        if tests_dict:
            all_tests.extend(tests_dict)
    
    # Combine into final output
    output = {
        "patient_data": patient_data,
        "tests": all_tests
    }
    
    # Save to JSON file
    output_file = "extracted_report.json"
    with open(output_file, "w", encoding="utf-8") as f:
        json.dump(output, f, indent=2, ensure_ascii=False)
    
    print(f"\nExtracted data saved to: {output_file}")
    print(f"Patient fields: {list(patient_data.keys())}")
    print(f"Number of tests extracted: {len(all_tests)}")
    print(f"Pages processed: {len(image_files)}")