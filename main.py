#!/usr/bin/env python3
"""
Loan Document Validation - AI-Powered Financial Document Processing

An enterprise-grade automation system for extracting and validating structured data 
from complex loan documents using advanced AI technologies. This system demonstrates 
cutting-edge document processing, machine learning integration, and financial data 
validation at scale.

Key Features:
- Multi-AI integration (OpenAI GPT-4/5 + Google Gemini)
- Advanced document classification and field extraction
- Sophisticated data comparison and reconciliation
- Support for complex financial documents (CAD, Loan Agreements, Promissory Notes)
- Dual processing modes for individual and combined documents
- Comprehensive validation and error handling

Author: Zachary Hada
"""

import os
import json
import logging
import time
from datetime import datetime
from typing import Dict, List, Optional, Tuple, Any
import pandas as pd
from dataclasses import dataclass
from pathlib import Path
import re
import numpy as np

# AI and document processing
import openai
import google.generativeai as genai

# PDF processing capabilities
import PyPDF2
import fitz  # PyMuPDF for better PDF text extraction

# Environment and utilities
from dotenv import load_dotenv
import io
from io import BytesIO

# Load environment variables
load_dotenv()

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s',
    handlers=[
        logging.FileHandler('loan_document_processing.log'),
        logging.StreamHandler()
    ]
)
logger = logging.getLogger(__name__)

@dataclass
class DocumentExtractionResult:
    """Data class for document extraction results."""
    loan_id: str
    document_type: str
    filename: str
    extracted_fields: Dict
    processing_time: float
    extraction_successful: bool
    error_message: Optional[str] = None
    confidence_score: Optional[float] = None

@dataclass
class ValidationResult:
    """Data class for field validation results."""
    field_name: str
    lst_value: Any
    extracted_value: Any
    match_status: str
    difference: Optional[float] = None
    tolerance_applied: float = 0.01

class LoanDocumentSchema:
    """
    Comprehensive loan document schema management.
    Handles complex field definitions and validation rules.
    """
    
    def __init__(self):
        self.schema = self._load_schema()
    
    def _load_schema(self) -> Dict:
        """Load the comprehensive loan document schema."""
        return {
            "properties": {
                "Filename": {
                    "description": "Name of file, to be filled programmatically.",
                    "type": "string"
                },
                "Document_Type": {
                    "description": "Type of loan document: 'loan_agreement', 'promissory_note', 'cad', or 'unclassified'.",
                    "type": "string",
                    "enum": ["loan_agreement", "promissory_note", "cad", "unclassified"]
                },
                "Loan_Folder_Name": {
                    "description": "Name of the loan folder containing this document.",
                    "type": "string"
                },
                "Folder_Guarantee_Structure": {
                    "description": "Guarantee structure determined from folder analysis.",
                    "type": "string"
                },
                "Loan_Amount": {
                    "description": "The principal loan amount in dollars (numeric value only).",
                    "oneOf": [
                        {"type": "number"},
                        {"type": "string", "enum": ["Not Found"]}
                    ]
                },
                "Origination_Points": {
                    "description": "Loan fee amount due at closing/execution.",
                    "oneOf": [
                        {"type": "number"},
                        {"type": "string", "enum": ["Not Found"]}
                    ]
                },
                "Payoff_Points": {
                    "description": "Loan fee amount due at maturity/payoff.",
                    "oneOf": [
                        {"type": "number"},
                        {"type": "string", "enum": ["Not Found"]}
                    ]
                },
                "Interest_Rate_Type": {
                    "description": "Type of interest rate structure.",
                    "type": "string",
                    "enum": ["fixed", "floating"]
                },
                "Interest_Rate": {
                    "description": "The interest rate percentage (numeric value only).",
                    "oneOf": [
                        {"type": "number"},
                        {"type": "string", "enum": ["Not Found"]}
                    ]
                },
                "Margin": {
                    "description": "The margin percentage for floating rate loans.",
                    "oneOf": [
                        {"type": "number"},
                        {"type": "string", "enum": ["Not Found"]}
                    ]
                },
                "SOFR_Value": {
                    "description": "The SOFR value used in rate calculations.",
                    "oneOf": [
                        {"type": "number"},
                        {"type": "string", "enum": ["Not Found"]}
                    ]
                },
                "Number_of_Extension_Options": {
                    "description": "Number of extension options available.",
                    "oneOf": [
                        {"type": "number"},
                        {"type": "string", "enum": ["Not Found"]}
                    ]
                },
                "Extension_Term_Months": {
                    "description": "Length of each extension period in months.",
                    "oneOf": [
                        {"type": "number"},
                        {"type": "string", "enum": ["Not Found"]}
                    ]
                },
                "Points_per_Extension": {
                    "description": "Fee charged for each extension.",
                    "oneOf": [
                        {"type": "number"},
                        {"type": "string", "enum": ["Not Found"]}
                    ]
                },
                "Interest_Reserve": {
                    "description": "Amount set aside for interest payments.",
                    "oneOf": [
                        {"type": "number"},
                        {"type": "string", "enum": ["Not Found"]}
                    ]
                },
                "Maturity_Date": {
                    "description": "The maturity date of the loan in YYYY-MM-DD format.",
                    "type": "string",
                    "format": "date"
                },
                "Origination_Date": {
                    "description": "The origination date of the loan in YYYY-MM-DD format.",
                    "type": "string",
                    "format": "date"
                },
                "Borrower_Name": {
                    "description": "Name of the borrower entity or individual.",
                    "type": "string"
                },
                "Lender_Name": {
                    "description": "Name of the lender entity.",
                    "type": "string"
                },
                "Property_Address": {
                    "description": "Address of the property securing the loan.",
                    "type": "string"
                },
                "Guarantee_Structure": {
                    "description": "Information about guarantors and guarantee type.",
                    "type": "string"
                },
                "Conditions_and_Covenants": {
                    "description": "Special conditions or covenants mentioned.",
                    "type": "string"
                },
                "Other_Fees": {
                    "description": "Additional fees beyond origination and payoff points.",
                    "type": "array",
                    "items": {
                        "type": "object",
                        "properties": {
                            "Fee_Type": {
                                "description": "Type or description of the fee.",
                                "type": "string"
                            },
                            "Fee_Amount": {
                                "description": "Amount of the fee (numeric value only).",
                                "type": "number"
                            },
                            "Fee_Timing": {
                                "description": "When the fee is due.",
                                "type": "string"
                            }
                        },
                        "required": ["Fee_Type"]
                    }
                },
                "Payment_Schedule": {
                    "description": "Payment frequency and structure.",
                    "type": "string"
                },
                "Default_Rate": {
                    "description": "Interest rate applied in case of default.",
                    "oneOf": [
                        {"type": "number"},
                        {"type": "string", "enum": ["Not Found"]}
                    ]
                },
                "Release_Pricing": {
                    "description": "Release pricing information for collateral release.",
                    "type": "string"
                }
            },
            "required": [
                "Filename",
                "Document_Type",
                "Loan_Folder_Name",
                "Folder_Guarantee_Structure",
                "Other_Fees"
            ]
        }

class MultiAIDocumentProcessor:
    """
    Advanced AI-powered document processing engine.
    Integrates multiple AI services for robust extraction and validation.
    """
    
    def __init__(self):
        self.openai_client = None
        self.gemini_model = None
        self.schema_manager = LoanDocumentSchema()
        self._initialize_ai_services()
    
    def _initialize_ai_services(self):
        """Initialize both OpenAI and Gemini services."""
        try:
            # Initialize OpenAI
            openai_api_key = os.getenv("OPENAI_API_KEY")
            if openai_api_key:
                self.openai_client = openai.OpenAI(api_key=openai_api_key)
                logger.info("✅ OpenAI GPT-4/5 initialized")
            else:
                logger.warning("⚠️ OPENAI_API_KEY not found")
            
            # Initialize Gemini
            gemini_api_key = os.getenv("GEMINI_API_KEY")
            if gemini_api_key:
                genai.configure(api_key=gemini_api_key)
                self.gemini_model = genai.GenerativeModel('gemini-2.5-flash')
                logger.info("✅ Google Gemini initialized")
            else:
                logger.warning("⚠️ GEMINI_API_KEY not found")
                
        except Exception as e:
            logger.error(f"❌ AI services initialization failed: {e}")
    
    def classify_document_type(self, file_path: str, content: str = None) -> str:
        """
        Advanced document classification using filename patterns and content analysis.
        """
        filename = Path(file_path).name.lower()
        
        # Primary classification based on filename
        if 'promissory' in filename:
            return 'promissory_note'
        elif 'cad' in filename or 'scad' in filename:
            return 'cad'
        elif 'loan' in filename and 'agreement' in filename:
            return 'loan_agreement'
        elif 'executed' in filename:
            # Executed documents often contain both loan agreement and promissory note
            return 'executed_combined'
        
        # Secondary classification using content analysis if available
        if content:
            content_lower = content.lower()
            if 'promissory note' in content_lower and 'loan agreement' not in content_lower:
                return 'promissory_note'
            elif 'construction advance deed' in content_lower or 'cad' in content_lower:
                return 'cad'
            elif 'loan agreement' in content_lower and 'promissory note' not in content_lower:
                return 'loan_agreement'
        
        return 'unclassified'
    
    def extract_text_from_markdown(self, file_path: str) -> str:
        """Extract text from Markdown file."""
        try:
            with open(file_path, 'r', encoding='utf-8') as file:
                return file.read()
        except Exception as e:
            logger.error(f"Error reading Markdown {file_path}: {e}")
            return ""
    
    def extract_text_from_pdf(self, file_path: str) -> str:
        """Extract text from PDF file using multiple methods."""
        try:
            # Primary method: PyMuPDF
            doc = fitz.open(file_path)
            text = ""
            for page in doc:
                text += page.get_text()
            doc.close()
            
            if text.strip():
                return text
            
            # Fallback method: PyPDF2
            logger.info("PyMuPDF extraction empty, trying PyPDF2...")
            with open(file_path, 'rb') as file:
                pdf_reader = PyPDF2.PdfReader(file)
                text = ""
                for page in pdf_reader.pages:
                    text += page.extract_text()
                return text
                
        except Exception as e:
            logger.error(f"Error reading PDF {file_path}: {e}")
            return ""
    
    def _generate_document_specific_prompt(self, document_type: str) -> str:
        """Generate specialized extraction prompts for different document types."""
        
        base_instructions = f"""
You are a loan document analysis expert specializing in {document_type.upper().replace('_', ' ')} documents. 
Extract information from the following document text and return it as JSON that strictly follows the provided schema.

JSON Schema to follow:
{json.dumps(self.schema_manager.schema, indent=2)}

For numeric fields, extract only the number without currency symbols, percentages, or text.
For dates, use YYYY-MM-DD format.
For fields that are specified but NOT found in the document, use "Not Found".
For fields that are not applicable to this document type, use null.
For arrays that have no items, use an empty array [].

Return only valid JSON that matches the schema exactly.
"""
        
        if document_type == 'loan_agreement':
            return base_instructions + """

LOAN AGREEMENT SPECIFIC EXTRACTION GUIDELINES:

For Origination_Points:
- Look for loan fees due at closing/execution in the Loan Fees and Expenses Section
- Example: "A non-refundable loan fee of $20000 shall be earned by Lender upon execution"
- This is typically the FIRST fee mentioned when multiple fees appear

For Payoff_Points:
- Look for fees due "on the Maturity Date", "at maturity", "upon payoff"
- Example: "A fee of $1500 shall be due and payable by Borrower on the Maturity Date"
- This is typically the SECOND fee mentioned when multiple fees appear

For Loan_Amount:
- Extract from Recitals section: "Borrower desires to borrow [amount] from Lender"
- May also appear as "Principal Amount", "Maximum Principal Amount"

For Extension Options:
- Number_of_Extension_Options: "borrower shall have {#} Options to extend"
- Extension_Term_Months: "extension shall not exceed {#} months"
- Points_per_Extension: "extension fee in the amount of {#}"

For Interest_Reserve:
- Look for "Interest Reserve", "Reserve for Interest", or "Interest Holdback"
- Example: "funds equal to an amount not to exceed {#}"

For Release_Pricing:
- Search for reconveyance/release patterns with percentage of par
- Format as "Yes - X%" if found, "No" if no liens mentioned

Document Text:
"""
        
        elif document_type == 'promissory_note':
            return base_instructions + """

PROMISSORY NOTE SPECIFIC EXTRACTION GUIDELINES:

For Interest_Rate_Type:
- "fixed": rate stays the same throughout loan term
- "floating": rate adjusts based on base rate plus margin

For Interest_Rate:
- For fixed rate loans: extract the fixed rate
- For floating rate loans: extract the floor rate or initial rate
- Remove percentage symbols, extract only numeric value

For Margin:
- Extract margin percentage for floating rate loans
- Often expressed as "SOFR + X%" or "base rate plus X%"

For SOFR_Value:
- Look for "Current SOFR Rate", "Base SOFR", or "Initial SOFR"
- Extract only the numeric value

Document Text:
"""
        
        elif document_type == 'cad':
            return base_instructions + """

CAD (CONSTRUCTION ADVANCE DEED) SPECIFIC EXTRACTION GUIDELINES:

For Origination_Points:
- Calculate: (origination fee percentage) × (loan amount)
- Look for patterns like "2.0% origination fee"
- Extract final calculated numeric value

For Payoff_Points:
- Calculate: (exit fee percentage) × (loan amount)
- Look for patterns like "1.5% exit fee"
- Extract final calculated numeric value

For Extension Options Pattern:
- From "{#}, {#}-month extension options ({#})"
- First number = Number_of_Extension_Options
- Second number = Extension_Term_Months
- Third number = Points_per_Extension

For Interest_Rate_Type and Interest_Rate:
- From "({#}) (fixed/floating)" pattern
- Extract rate type and numeric rate value

For Guarantee_Structure:
- Extract complete information next to "Guarantor(s)"
- Include both guarantor names AND guarantee type

For Conditions_and_Covenants:
- Extract information next to "special conditions"

Document Text:
"""
        
        else:
            return base_instructions + "\nDocument Text:\n"
    
    def extract_fields_with_openai(self, content: str, document_type: str) -> Dict:
        """Extract fields using OpenAI GPT-4/5."""
        if not self.openai_client:
            return {"extraction_error": "OpenAI client not available"}
        
        try:
            logger.info(f"🤖 Processing with OpenAI GPT-4 for {document_type}")
            
            prompt = self._generate_document_specific_prompt(document_type) + content
            
            response = self.openai_client.chat.completions.create(
                model="gpt-4-1106-preview",
                messages=[
                    {"role": "system", "content": "You are an expert loan document analyst. Extract information accurately and return only valid JSON."},
                    {"role": "user", "content": prompt}
                ],
                temperature=0.1,
                max_tokens=4000
            )
            
            result = response.choices[0].message.content.strip()
            
            # Clean and parse JSON response
            clean_text = self._clean_json_response(result)
            return json.loads(clean_text)
            
        except Exception as e:
            logger.error(f"❌ OpenAI extraction failed: {e}")
            return {"extraction_error": str(e)}
    
    def extract_fields_with_gemini(self, content: str, document_type: str) -> Dict:
        """Extract fields using Google Gemini."""
        if not self.gemini_model:
            return {"extraction_error": "Gemini model not available"}
        
        try:
            logger.info(f"🤖 Processing with Google Gemini for {document_type}")
            
            prompt = self._generate_document_specific_prompt(document_type) + content
            
            response = self.gemini_model.generate_content(
                prompt,
                generation_config=genai.types.GenerationConfig(
                    temperature=0,
                    max_output_tokens=8192
                )
            )
            
            if not response.candidates or not response.candidates[0].content.parts:
                return {"extraction_error": "AI response blocked or empty"}
            
            result = response.text.strip()
            
            # Clean and parse JSON response
            clean_text = self._clean_json_response(result)
            return json.loads(clean_text)
            
        except Exception as e:
            logger.error(f"❌ Gemini extraction failed: {e}")
            return {"extraction_error": str(e)}
    
    def _clean_json_response(self, response_text: str) -> str:
        """Clean AI response text for JSON parsing."""
        clean_text = response_text.strip()
        
        # Remove code block markers
        if clean_text.startswith('```json'):
            clean_text = clean_text[7:]
        if clean_text.startswith('```'):
            clean_text = clean_text[3:]
        if clean_text.endswith('```'):
            clean_text = clean_text[:-3]
        clean_text = clean_text.strip()
        
        # Remove trailing commas
        clean_text = re.sub(r",\s*([\]}])", r"\1", clean_text)
        
        return clean_text
    
    def extract_with_dual_ai(self, content: str, document_type: str) -> Dict:
        """
        Extract fields using both AI services and combine results for higher accuracy.
        """
        openai_result = self.extract_fields_with_openai(content, document_type)
        gemini_result = self.extract_fields_with_gemini(content, document_type)
        
        # If both succeed, combine results with preference for non-null values
        if "extraction_error" not in openai_result and "extraction_error" not in gemini_result:
            combined_result = {}
            all_fields = set(openai_result.keys()) | set(gemini_result.keys())
            
            for field in all_fields:
                openai_val = openai_result.get(field)
                gemini_val = gemini_result.get(field)
                
                # Prefer non-null, non-"Not Found" values
                if openai_val is not None and openai_val != "Not Found":
                    combined_result[field] = openai_val
                elif gemini_val is not None and gemini_val != "Not Found":
                    combined_result[field] = gemini_val
                else:
                    combined_result[field] = openai_val or gemini_val
            
            logger.info("✅ Dual AI extraction successful - combined results")
            return combined_result
        
        # If only one succeeds, use that result
        elif "extraction_error" not in openai_result:
            logger.info("✅ OpenAI extraction successful")
            return openai_result
        elif "extraction_error" not in gemini_result:
            logger.info("✅ Gemini extraction successful")
            return gemini_result
        
        # If both fail, return error
        else:
            error_msg = f"Both AI services failed. OpenAI: {openai_result.get('extraction_error', 'Unknown')}. Gemini: {gemini_result.get('extraction_error', 'Unknown')}"
            logger.error(f"❌ {error_msg}")
            return {"extraction_error": error_msg}

class DualFileProcessor:
    """
    Specialized processor for handling dual file scenarios:
    CAD + Executed documents for comprehensive loan analysis.
    """
    
    def __init__(self, ai_processor: MultiAIDocumentProcessor):
        self.ai_processor = ai_processor
    
    def identify_cad_file(self, folder_path: str) -> Optional[str]:
        """Find CAD markdown file in the folder."""
        for root, dirs, files in os.walk(folder_path):
            for file in files:
                if file.lower().endswith('.md'):
                    filename_lower = file.lower()
                    if 'cad' in filename_lower or 'scad' in filename_lower:
                        return os.path.join(root, file)
        return None
    
    def identify_executed_file(self, folder_path: str) -> Optional[str]:
        """Find executed PDF or markdown file in the folder."""
        for root, dirs, files in os.walk(folder_path):
            for file in files:
                filename_lower = file.lower()
                if 'executed' in filename_lower:
                    if file.lower().endswith(('.pdf', '.md')):
                        return os.path.join(root, file)
        return None
    
    def split_executed_document(self, content: str) -> Dict[str, str]:
        """
        Use AI to split combined executed document into loan agreement and promissory note sections.
        """
        if not self.ai_processor.gemini_model:
            logger.warning("Gemini not available for document splitting")
            return {'loan_agreement': content, 'promissory_note': content}
        
        instruction = """
        You will receive markdown content of an executed loan document that contains 
        multiple documents: a LOAN AGREEMENT and a PROMISSORY NOTE.
        
        Split this into separate sections and return JSON with two keys:
        'loan_agreement' and 'promissory_note'. Each value must be the exact 
        substring for that document. If a section is not present, return empty string.
        
        Use headings like 'LOAN AGREEMENT', 'PROMISSORY NOTE', 'THIS LOAN AGREEMENT',
        'THIS PROMISSORY NOTE' and signature blocks to identify sections.
        """
        
        try:
            response = self.ai_processor.gemini_model.generate_content(
                instruction + "\n\n---\n\n" + content,
                generation_config=genai.types.GenerationConfig(
                    temperature=0,
                    max_output_tokens=8192
                )
            )
            
            if response and response.text:
                clean_text = self.ai_processor._clean_json_response(response.text)
                result = json.loads(clean_text)
                
                # Validate that extracted content is actually from original
                la_content = result.get('loan_agreement', '')
                pn_content = result.get('promissory_note', '')
                
                if la_content and la_content not in content:
                    la_content = content
                if pn_content and pn_content not in content:
                    pn_content = content
                
                return {
                    'loan_agreement': la_content or content,
                    'promissory_note': pn_content or content
                }
        except Exception as e:
            logger.warning(f"Document splitting failed, using full content: {e}")
        
        return {'loan_agreement': content, 'promissory_note': content}
    
    def process_dual_files(self, cad_file_path: str, executed_file_path: str, loan_folder_name: str = "") -> Tuple[Optional[Dict], Optional[Dict], Optional[Dict]]:
        """
        Process both CAD and executed files, returning CAD, Loan Agreement, and Promissory Note results.
        """
        cad_result = None
        la_result = None
        pn_result = None
        
        # Process CAD file
        if cad_file_path and os.path.exists(cad_file_path):
            logger.info(f"📄 Processing CAD file: {os.path.basename(cad_file_path)}")
            cad_content = self.ai_processor.extract_text_from_markdown(cad_file_path)
            
            if cad_content.strip():
                cad_fields = self.ai_processor.extract_with_dual_ai(cad_content, 'cad')
                
                if "extraction_error" not in cad_fields:
                    cad_result = self._create_document_result(
                        cad_fields, 'cad', os.path.basename(cad_file_path), loan_folder_name
                    )
        
        # Process executed file
        if executed_file_path and os.path.exists(executed_file_path):
            logger.info(f"📄 Processing executed file: {os.path.basename(executed_file_path)}")
            
            # Extract content based on file type
            if executed_file_path.lower().endswith('.pdf'):
                executed_content = self.ai_processor.extract_text_from_pdf(executed_file_path)
            else:
                executed_content = self.ai_processor.extract_text_from_markdown(executed_file_path)
            
            if executed_content.strip():
                # Split into loan agreement and promissory note sections
                sections = self.split_executed_document(executed_content)
                
                # Process loan agreement section
                la_content = sections.get('loan_agreement', executed_content)
                la_fields = self.ai_processor.extract_with_dual_ai(la_content, 'loan_agreement')
                
                if "extraction_error" not in la_fields:
                    la_result = self._create_document_result(
                        la_fields, 'loan_agreement', os.path.basename(executed_file_path), loan_folder_name
                    )
                
                # Process promissory note section
                pn_content = sections.get('promissory_note', executed_content)
                pn_fields = self.ai_processor.extract_with_dual_ai(pn_content, 'promissory_note')
                
                if "extraction_error" not in pn_fields:
                    pn_result = self._create_document_result(
                        pn_fields, 'promissory_note', os.path.basename(executed_file_path), loan_folder_name
                    )
        
        return cad_result, la_result, pn_result
    
    def _create_document_result(self, fields: Dict, doc_type: str, filename: str, loan_folder_name: str) -> Dict:
        """Create standardized document result with document-type-specific field names."""
        
        # Document-type-specific field mapping
        field_mappings = {
            'loan_agreement': {
                'Origination_Points': 'Origination_Points_Loan_Agreement',
                'Payoff_Points': 'Payoff_Points_Loan_Agreement',
                'Loan_Amount': 'Loan_Amount_Loan_Agreement',
                'Number_of_Extension_Options': 'Number_of_Extension_Options_Loan_Agreement',
                'Extension_Term_Months': 'Extension_Term_Months_Loan_Agreement',
                'Points_per_Extension': 'Points_per_Extension_Loan_Agreement',
                'Interest_Reserve': 'Interest_Reserve_Loan_Agreement',
                'Release_Pricing': 'Release_Pricing_Loan_Agreement'
            },
            'promissory_note': {
                'Interest_Rate_Type': 'Interest_Rate_Type_Promissory_Note',
                'Interest_Rate': 'Interest_Rate_Promissory_Note',
                'Margin': 'Margin_Promissory_Note',
                'SOFR_Value': 'SOFR_Value_Promissory_Note',
                'Release_Pricing': 'Release_Pricing_Promissory_Note'
            },
            'cad': {
                'Origination_Points': 'Origination_Points_CAD',
                'Payoff_Points': 'Payoff_Points_CAD',
                'Loan_Amount': 'Loan_Amount_CAD',
                'Number_of_Extension_Options': 'Number_of_Extension_Options_CAD',
                'Extension_Term_Months': 'Extension_Term_Months_CAD',
                'Points_per_Extension': 'Points_per_Extension_CAD',
                'Interest_Reserve': 'Interest_Reserve_CAD',
                'Interest_Rate_Type': 'Interest_Rate_Type_CAD',
                'Interest_Rate': 'Interest_Rate_CAD',
                'Margin': 'Margin_CAD',
                'SOFR_Value': 'SOFR_Value_CAD',
                'Guarantee_Structure': 'Guarantee_Structure_CAD',
                'Conditions_and_Covenants': 'Conditions_and_Covenants_CAD'
            }
        }
        
        # Convert to document-specific field names
        doc_specific_fields = {}
        mapping = field_mappings.get(doc_type, {})
        
        for original_field, value in fields.items():
            if original_field in mapping:
                doc_specific_field = mapping[original_field]
                doc_specific_fields[doc_specific_field] = value
            else:
                doc_specific_fields[original_field] = value
        
        # Add metadata
        doc_specific_fields.update({
            'Filename': filename,
            'Document_Type': doc_type,
            'Loan_Folder_Name': loan_folder_name,
            'Source_File_Type': f"{doc_type.replace('_', ' ').title()}"
        })
        
        return doc_specific_fields

class DataComparisonEngine:
    """
    Advanced data comparison and validation engine.
    Handles reconciliation between extracted data and LST system data.
    """
    
    def __init__(self):
        self.tolerance_settings = {
            'default': 0.01,
            'monetary': 1.50,
            'percentage': 0.01,
            'integer': 0
        }
    
    def load_and_transform_lst_data(self, lst_file_path: str) -> pd.DataFrame:
        """
        Load and transform LST data according to business rules.
        """
        try:
            lst_df = pd.read_excel(lst_file_path, sheet_name='LST Values')
            logger.info(f"📊 Loaded LST data: {lst_df.shape}")
            
            # Transform LST columns
            lst_transformed = self._transform_lst_columns(lst_df)
            
            logger.info(f"📊 Transformed LST data: {lst_transformed.shape}")
            return lst_transformed
            
        except Exception as e:
            logger.error(f"❌ LST data loading failed: {e}")
            return pd.DataFrame()
    
    def _transform_lst_columns(self, lst_df: pd.DataFrame) -> pd.DataFrame:
        """Apply LST-specific transformations and calculations."""
        
        lst_transformed = lst_df.copy()
        
        # Column renaming mapping
        column_mapping = {
            'Loan ID (LOS)': 'LST_Loan_ID',
            'Full Property Address (LOS)': 'LST_Full_Property_Address',
            'City (LOS)': 'LST_City',
            'Loan Stage (LOS)': 'LST_Loan_Stage',
            'Sponsor Parent (LST)': 'LST_Sponsor_Parent',
            'Funding Date (LOS)': 'LST_Funding_Date',
            'Loan Amount (LOS)': 'LST_Loan_Amount',
            'No of Extensions (LST)': 'LST_No_of_Extensions',
            'Extension Term months (LST)': 'LST_Extension_Term_months',
            'Amount of Interest Reserve (LST)': 'LST_Amount_of_Interest_Reserve',
            'Interest Rate Type (LST)': 'LST_Interest_Rate_Type',
            'Fixed Rate (LST)': 'LST_Fixed_Rate',
            'Floor Rate (LST)': 'LST_Floor_Rate',
            'Margin (LST)': 'LST_Margin',
            'SOFR Index (LST)': 'LST_SOFR_Index'
        }
        
        lst_transformed = lst_transformed.rename(columns=column_mapping)
        
        # Transform Origination Points: (origination points) * loan amount
        if 'Origination Points (LST)' in lst_df.columns and 'Loan Amount (LOS)' in lst_df.columns:
            orig_points = pd.to_numeric(lst_df['Origination Points (LST)'], errors='coerce')
            loan_amount = pd.to_numeric(lst_df['Loan Amount (LOS)'], errors='coerce')
            lst_transformed['LST_Origination_Points'] = (orig_points * loan_amount).round(2)
        
        # Transform Payoff Points: (payoff points) * loan amount
        if 'Payoff Points % (LST)' in lst_df.columns and 'Loan Amount (LOS)' in lst_df.columns:
            payoff_points = pd.to_numeric(lst_df['Payoff Points % (LST)'], errors='coerce')
            loan_amount = pd.to_numeric(lst_df['Loan Amount (LOS)'], errors='coerce')
            lst_transformed['LST_Payoff_Points'] = (payoff_points * loan_amount).round(2)
        
        # Combine Fixed Rate and Floor Rate into unified rate
        lst_transformed['LST_rate'] = None
        
        if 'Fixed Rate (LST)' in lst_df.columns:
            fixed_rate = pd.to_numeric(lst_df['Fixed Rate (LST)'], errors='coerce')
            mask_fixed = pd.notna(fixed_rate)
            lst_transformed.loc[mask_fixed, 'LST_rate'] = (fixed_rate[mask_fixed] * 100).round(2)
        
        if 'Floor Rate (LST)' in lst_df.columns:
            floor_rate = pd.to_numeric(lst_df['Floor Rate (LST)'], errors='coerce')
            mask_floor = pd.isna(lst_transformed['LST_rate']) & pd.notna(floor_rate)
            lst_transformed.loc[mask_floor, 'LST_rate'] = (floor_rate[mask_floor] * 100).round(2)
        
        return lst_transformed
    
    def create_comprehensive_comparison(self, lst_df: pd.DataFrame, extraction_df: pd.DataFrame) -> pd.DataFrame:
        """
        Create comprehensive comparison between LST and extracted data.
        """
        logger.info("🔍 Creating comprehensive data comparison...")
        
        # Prepare data for merging
        lst_for_merge = lst_df.copy()
        if 'LST_Loan_ID' in lst_for_merge.columns:
            lst_for_merge['Loan_ID'] = lst_for_merge['LST_Loan_ID'].astype(str)
        
        ext_for_merge = extraction_df.copy()
        if 'Loan ID' in ext_for_merge.columns:
            ext_for_merge['Loan_ID'] = ext_for_merge['Loan ID'].astype(str)
        
        # Merge datasets
        if 'Loan_ID' in lst_for_merge.columns and 'Loan_ID' in ext_for_merge.columns:
            merged_df = pd.merge(
                lst_for_merge,
                ext_for_merge,
                on='Loan_ID',
                how='outer',
                suffixes=('_LST_DATA', '_EXT_DATA')
            )
            
            # Create detailed field-by-field comparison
            comparison_df = self._create_field_comparison_table(merged_df)
            
            logger.info(f"📊 Comparison complete: {len(comparison_df)} comparison records")
            return comparison_df
        
        else:
            logger.error("❌ Cannot merge - missing Loan ID columns")
            return pd.DataFrame()
    
    def _create_field_comparison_table(self, merged_df: pd.DataFrame) -> pd.DataFrame:
        """Create detailed field-by-field comparison table."""
        
        field_mappings = {
            'Loan_Amount': {
                'lst_col': 'LST_Loan_Amount',
                'cad_col': 'Loan_Amount_CAD',
                'agreement_col': 'Loan_Amount_Loan_Agreement'
            },
            'Extension_Term_Months': {
                'lst_col': 'LST_Extension_Term_months',
                'cad_col': 'Extension_Term_Months_CAD',
                'agreement_col': 'Extension_Term_Months_Loan_Agreement'
            },
            'Interest_Reserve': {
                'lst_col': 'LST_Amount_of_Interest_Reserve',
                'cad_col': 'Interest_Reserve_CAD',
                'agreement_col': 'Interest_Reserve_Loan_Agreement'
            },
            'Number_of_Extensions': {
                'lst_col': 'LST_No_of_Extensions',
                'cad_col': 'Number_of_Extension_Options_CAD',
                'agreement_col': 'Number_of_Extension_Options_Loan_Agreement'
            },
            'Origination_Points': {
                'lst_col': 'LST_Origination_Points',
                'cad_col': 'Origination_Points_CAD',
                'agreement_col': 'Origination_Points_Loan_Agreement'
            },
            'Payoff_Points': {
                'lst_col': 'LST_Payoff_Points',
                'cad_col': 'Payoff_Points_CAD',
                'agreement_col': 'Payoff_Points_Loan_Agreement'
            },
            'Margin': {
                'lst_col': 'LST_Margin',
                'cad_col': 'Margin_CAD',
                'agreement_col': 'Margin_Promissory_Note'
            }
        }
        
        comparison_records = []
        
        for _, row in merged_df.iterrows():
            loan_id = row.get('Loan_ID', 'Unknown')
            property_address = row.get('LST_Full_Property_Address', row.get('Property_Address', 'Unknown'))
            
            for field_name, mapping in field_mappings.items():
                # Get values from different sources
                lst_value = row.get(mapping['lst_col'])
                cad_value = row.get(mapping['cad_col'])
                agreement_value = row.get(mapping['agreement_col'])
                
                # Convert to numeric for comparison
                lst_numeric = pd.to_numeric(lst_value, errors='coerce')
                cad_numeric = pd.to_numeric(cad_value, errors='coerce')
                agreement_numeric = pd.to_numeric(agreement_value, errors='coerce')
                
                # Determine appropriate tolerance
                tolerance = self.tolerance_settings['monetary'] if 'Points' in field_name or 'Amount' in field_name else self.tolerance_settings['default']
                
                # Calculate differences and match status
                validation_results = self._validate_field_matches(
                    lst_numeric, cad_numeric, agreement_numeric, tolerance
                )
                
                # Create comparison record
                record = {
                    'Loan_ID': loan_id,
                    'Property_Address': property_address,
                    'Field_Name': field_name,
                    'LST_Value': lst_value,
                    'CAD_Value': cad_value,
                    'Agreement_Value': agreement_value,
                    'CAD_vs_Agreement_Difference': validation_results['cad_agreement_diff'],
                    'LST_vs_Agreement_Difference': validation_results['lst_agreement_diff'],
                    'CAD_Agreement_Match': validation_results['cad_agreement_match'],
                    'LST_Agreement_Match': validation_results['lst_agreement_match'],
                    'All_Three_Match': validation_results['all_match'],
                    'Tolerance_Applied': tolerance
                }
                
                comparison_records.append(record)
        
        return pd.DataFrame(comparison_records).sort_values(['Loan_ID', 'Field_Name'])
    
    def _validate_field_matches(self, lst_val: float, cad_val: float, agreement_val: float, tolerance: float) -> Dict:
        """Validate field matches with specified tolerance."""
        
        def calculate_match(val1, val2, tol):
            if pd.isna(val1) or pd.isna(val2):
                return 'N/A', None
            diff = abs(val1 - val2)
            match = 'MATCH' if diff <= tol else 'MISMATCH'
            return match, val1 - val2
        
        cad_agreement_match, cad_agreement_diff = calculate_match(cad_val, agreement_val, tolerance)
        lst_agreement_match, lst_agreement_diff = calculate_match(lst_val, agreement_val, tolerance)
        
        # Determine if all three match
        all_match = 'N/A'
        if cad_agreement_match != 'N/A' or lst_agreement_match != 'N/A':
            if cad_agreement_match == 'MATCH' and lst_agreement_match == 'MATCH':
                all_match = 'MATCH'
            elif cad_agreement_match == 'MISMATCH' or lst_agreement_match == 'MISMATCH':
                all_match = 'MISMATCH'
        
        return {
            'cad_agreement_diff': cad_agreement_diff,
            'lst_agreement_diff': lst_agreement_diff,
            'cad_agreement_match': cad_agreement_match,
            'lst_agreement_match': lst_agreement_match,
            'all_match': all_match
        }
    
    def create_four_row_format(self, lst_df: pd.DataFrame, extraction_df: pd.DataFrame) -> pd.DataFrame:
        """
        Create standardized four-row format: CAD, Loan Agreement, Promissory Note, LST.
        """
        logger.info("📋 Creating four-row format output...")
        
        # Get all unique loan IDs
        lst_loan_ids = set()
        extraction_loan_ids = set()
        
        if 'LST_Loan_ID' in lst_df.columns:
            lst_loan_ids = set(lst_df['LST_Loan_ID'].dropna().astype(str))
        
        if 'Loan ID' in extraction_df.columns:
            extraction_loan_ids = set(extraction_df['Loan ID'].dropna().astype(str))
        
        all_loan_ids = lst_loan_ids.union(extraction_loan_ids)
        
        output_rows = []
        
        for loan_id in sorted(all_loan_ids):
            # Get data for this loan
            lst_data = lst_df[lst_df['LST_Loan_ID'].astype(str) == str(loan_id)]
            extraction_data = extraction_df[extraction_df['Loan ID'].astype(str) == str(loan_id)]
            
            # Separate by document type
            cad_data = extraction_data[extraction_data['Document Type'].str.contains('CAD', case=False, na=False)]
            la_data = extraction_data[extraction_data['Document Type'].str.contains('Loan Agreement', case=False, na=False)]
            prom_data = extraction_data[extraction_data['Document Type'].str.contains('Promissory', case=False, na=False)]
            
            # Create standardized rows
            output_rows.extend([
                self._create_standardized_row(loan_id, 'CAD', cad_data),
                self._create_standardized_row(loan_id, 'LA', la_data),
                self._create_standardized_row(loan_id, 'Prom Note', prom_data),
                self._create_standardized_row(loan_id, 'LST', lst_data, is_lst=True)
            ])
        
        return pd.DataFrame(output_rows)
    
    def _create_standardized_row(self, loan_id: str, doc_type: str, data: pd.DataFrame, is_lst: bool = False) -> Dict:
        """Create a standardized row for the four-row format."""
        
        row = {
            'Loan ID': loan_id,
            'Document Type': doc_type,
            'Filename': doc_type,
            'Document_Type': doc_type.lower().replace(' ', '_'),
            'Loan_Amount': '',
            'Origination_Points': '',
            'Payoff_Points': '',
            'Interest_Rate_Type': '',
            'Interest_Rate': '',
            'Margin': '',
            'SOFR_Value': '',
            'Number_of_Extension_Options': '',
            'Extension_Term_Months': '',
            'Points_per_Extension': '',
            'Interest_Reserve': '',
            'Property_Address': '',
            'Borrower_Name': '',
            'Lender_Name': ''
        }
        
        if len(data) > 0:
            record = data.iloc[0]
            
            if is_lst:
                # Map LST fields
                field_mapping = {
                    'Loan_Amount': 'LST_Loan_Amount',
                    'Origination_Points': 'LST_Origination_Points',
                    'Payoff_Points': 'LST_Payoff_Points',
                    'Interest_Rate_Type': 'LST_Interest_Rate_Type',
                    'Interest_Rate': 'LST_rate',
                    'Margin': 'LST_Margin',
                    'SOFR_Value': 'LST_SOFR_Index',
                    'Number_of_Extension_Options': 'LST_No_of_Extensions',
                    'Extension_Term_Months': 'LST_Extension_Term_months',
                    'Interest_Reserve': 'LST_Amount_of_Interest_Reserve',
                    'Property_Address': 'LST_Full_Property_Address'
                }
            else:
                # Map extraction fields based on document type
                if doc_type == 'CAD':
                    field_mapping = {
                        'Loan_Amount': 'Loan_Amount_CAD',
                        'Origination_Points': 'Origination_Points_CAD',
                        'Payoff_Points': 'Payoff_Points_CAD',
                        'Interest_Rate_Type': 'Interest_Rate_Type_CAD',
                        'Interest_Rate': 'Interest_Rate_CAD',
                        'Margin': 'Margin_CAD',
                        'SOFR_Value': 'SOFR_Value_CAD'
                    }
                elif doc_type == 'LA':
                    field_mapping = {
                        'Loan_Amount': 'Loan_Amount_Loan_Agreement',
                        'Origination_Points': 'Origination_Points_Loan_Agreement',
                        'Payoff_Points': 'Payoff_Points_Loan_Agreement',
                        'Number_of_Extension_Options': 'Number_of_Extension_Options_Loan_Agreement',
                        'Extension_Term_Months': 'Extension_Term_Months_Loan_Agreement',
                        'Interest_Reserve': 'Interest_Reserve_Loan_Agreement'
                    }
                elif doc_type == 'Prom Note':
                    field_mapping = {
                        'Interest_Rate_Type': 'Interest_Rate_Type_Promissory_Note',
                        'Interest_Rate': 'Interest_Rate_Promissory_Note',
                        'Margin': 'Margin_Promissory_Note',
                        'SOFR_Value': 'SOFR_Value_Promissory_Note'
                    }
                else:
                    field_mapping = {}
            
            # Apply field mapping
            for std_field, source_field in field_mapping.items():
                if source_field in record.index:
                    value = record[source_field]
                    if pd.notna(value) and value != '':
                        row[std_field] = value
        
        return row

class LoanDocumentValidationPipeline:
    """
    Main orchestration class for the complete loan document validation pipeline.
    Coordinates AI processing, data comparison, and comprehensive reporting.
    """
    
    def __init__(self):
        self.ai_processor = MultiAIDocumentProcessor()
        self.dual_processor = DualFileProcessor(self.ai_processor)
        self.comparison_engine = DataComparisonEngine()
        
    def analyze_folder_guarantee_structure(self, folder_path: str) -> str:
        """Analyze folder contents to determine guarantee structure."""
        files_in_folder = []
        
        for root, dirs, files in os.walk(folder_path):
            for file in files:
                files_in_folder.append(file.lower())
        
        # Check for guarantee combinations
        has_repayment = any('repayment' in f and 'guarantee' in f for f in files_in_folder)
        has_completion = any('completion' in f and 'guarantee' in f for f in files_in_folder)
        
        if has_repayment and has_completion:
            return "Repayment + Completion Guarantee"
        elif has_repayment:
            return "Repayment Guarantee Only"
        elif has_completion:
            return "Completion Guarantee Only"
        else:
            return "No guarantee documents found"
    
    def process_loan_folders_dual_mode(self, folder_path: str, max_folders: int = None) -> List[Dict]:
        """
        Process loan folders in dual-file mode (CAD + Executed documents).
        """
        logger.info(f"🚀 Starting dual-file processing: {folder_path}")
        if max_folders:
            logger.info(f"🎯 Processing limit: {max_folders} folders")
        
        results = []
        processed_folders = 0
        
        # Get loan folders
        loan_folders = []
        if os.path.exists(folder_path):
            for item in os.listdir(folder_path):
                item_path = os.path.join(folder_path, item)
                if os.path.isdir(item_path):
                    loan_folders.append(item_path)
        
        logger.info(f"📁 Found {len(loan_folders)} loan folders")
        
        for loan_folder in loan_folders:
            if max_folders and processed_folders >= max_folders:
                logger.info(f"🛑 Reached folder limit: {max_folders}")
                break
            
            loan_folder_name = os.path.basename(loan_folder)
            logger.info(f"\n📂 Processing folder {processed_folders + 1}: {loan_folder_name}")
            
            # Find target files
            cad_file = self.dual_processor.identify_cad_file(loan_folder)
            executed_file = self.dual_processor.identify_executed_file(loan_folder)
            
            if cad_file:
                logger.info(f"📄 Found CAD file: {os.path.basename(cad_file)}")
            if executed_file:
                logger.info(f"📄 Found executed file: {os.path.basename(executed_file)}")
            
            # Process files if found
            if cad_file or executed_file:
                guarantee_structure = self.analyze_folder_guarantee_structure(loan_folder)
                
                try:
                    cad_result, la_result, pn_result = self.dual_processor.process_dual_files(
                        cad_file, executed_file, loan_folder_name
                    )
                    
                    # Add guarantee structure to results
                    for result in [cad_result, la_result, pn_result]:
                        if result:
                            result['Folder_Guarantee_Structure'] = guarantee_structure
                            results.append(result)
                    
                    logger.info(f"✅ Processed folder: {loan_folder_name}")
                    
                except Exception as e:
                    logger.error(f"❌ Error processing {loan_folder_name}: {e}")
                
                # Rate limiting
                time.sleep(1)
            else:
                logger.warning(f"⚠️ No target files found in {loan_folder_name}")
            
            processed_folders += 1
        
        logger.info(f"\n📊 DUAL-FILE PROCESSING SUMMARY:")
        logger.info(f"📁 Folders processed: {processed_folders}")
        logger.info(f"📄 Documents extracted: {len(results)}")
        
        return results
    
    def run_validation_pipeline(self, loan_folder_path: str, lst_file_path: str = None, max_folders: int = None) -> Dict:
        """
        Run the complete validation pipeline with data comparison.
        """
        start_time = datetime.now()
        logger.info("🚀 STARTING LOAN DOCUMENT VALIDATION PIPELINE")
        logger.info("=" * 60)
        
        try:
            # Step 1: Process loan documents
            logger.info("📄 Step 1: Processing loan documents...")
            extraction_results = self.process_loan_folders_dual_mode(loan_folder_path, max_folders)
            
            if not extraction_results:
                return {"error": "No documents were processed"}
            
            # Convert to DataFrame
            extraction_df = pd.DataFrame(extraction_results)
            
            # Step 2: Load and compare with LST data (if provided)
            comparison_df = None
            four_row_df = None
            
            if lst_file_path and os.path.exists(lst_file_path):
                logger.info("📊 Step 2: Loading LST data and performing comparison...")
                
                lst_df = self.comparison_engine.load_and_transform_lst_data(lst_file_path)
                
                if not lst_df.empty:
                    # Create comprehensive comparison
                    comparison_df = self.comparison_engine.create_comprehensive_comparison(lst_df, extraction_df)
                    
                    # Create four-row format
                    four_row_df = self.comparison_engine.create_four_row_format(lst_df, extraction_df)
                    
                    logger.info("✅ Data comparison completed")
            
            # Step 3: Generate summary and save results
            end_time = datetime.now()
            processing_time = end_time - start_time
            
            summary = {
                "pipeline_start_time": start_time.isoformat(),
                "pipeline_end_time": end_time.isoformat(),
                "total_processing_time": str(processing_time),
                "folders_processed": len(set(r.get('Loan_Folder_Name', '') for r in extraction_results)),
                "documents_extracted": len(extraction_results),
                "document_types": {
                    "CAD": len([r for r in extraction_results if r.get('Document_Type') == 'cad']),
                    "Loan Agreement": len([r for r in extraction_results if r.get('Document_Type') == 'loan_agreement']),
                    "Promissory Note": len([r for r in extraction_results if r.get('Document_Type') == 'promissory_note'])
                },
                "comparison_performed": comparison_df is not None,
                "four_row_format_created": four_row_df is not None
            }
            
            # Save results
            timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            excel_file = f"loan_document_validation_results_{timestamp}.xlsx"
            
            self._save_comprehensive_results(
                extraction_df, comparison_df, four_row_df, summary, excel_file
            )
            
            summary["output_file"] = excel_file
            
            logger.info("✅ PIPELINE COMPLETED SUCCESSFULLY!")
            logger.info(f"📊 Documents extracted: {summary['documents_extracted']}")
            logger.info(f"📁 Folders processed: {summary['folders_processed']}")
            logger.info(f"⏱️ Total time: {summary['total_processing_time']}")
            logger.info(f"📄 Results saved: {excel_file}")
            
            return summary
            
        except Exception as e:
            logger.error(f"❌ Pipeline failed: {e}")
            return {"error": str(e)}
    
    def _save_comprehensive_results(self, extraction_df: pd.DataFrame, comparison_df: pd.DataFrame, 
                                   four_row_df: pd.DataFrame, summary: Dict, excel_file: str):
        """Save comprehensive results to Excel with multiple sheets."""
        
        try:
            with pd.ExcelWriter(excel_file, engine='openpyxl') as writer:
                # Main extraction results
                extraction_df.to_excel(writer, sheet_name='Extraction_Results', index=False)
                
                # Four-row format (if available)
                if four_row_df is not None:
                    four_row_df.to_excel(writer, sheet_name='Four_Row_Format', index=False)
                
                # Detailed comparison (if available)
                if comparison_df is not None:
                    comparison_df.to_excel(writer, sheet_name='Detailed_Comparison', index=False)
                
                # Summary information
                summary_df = pd.DataFrame([summary])
                summary_df.to_excel(writer, sheet_name='Pipeline_Summary', index=False)
            
            logger.info(f"💾 Comprehensive results saved: {excel_file}")
            
        except Exception as e:
            logger.error(f"❌ Results saving failed: {e}")

def main():
    """
    Main execution function for the Loan Document Validation Pipeline.
    Demonstrates the complete enterprise-grade document processing system.
    """
    print("💼 LOAN DOCUMENT VALIDATION PIPELINE")
    print("=" * 60)
    print("🤖 AI-Powered Financial Document Processing")
    print("🔧 Technologies: OpenAI GPT-4/5, Google Gemini, Advanced NLP")
    print("=" * 60)
    
    # Initialize pipeline
    pipeline = LoanDocumentValidationPipeline()
    
    # Check AI service availability
    if not pipeline.ai_processor.openai_client and not pipeline.ai_processor.gemini_model:
        print("❌ No AI services available. Please check your API keys.")
        print("Required: OPENAI_API_KEY and/or GEMINI_API_KEY")
        return
    
    print("📋 PROCESSING OPTIONS:")
    print("1. Process loan folders (with limit)")
    print("2. Process all loan folders") 
    print("3. Full validation pipeline (with LST comparison)")
    print("4. Test schema extraction")
    print("5. Quit")
    
    while True:
        command = input("\nEnter choice (1/2/3/4/5): ").strip()
        
        if command == '5':
            break
        
        elif command in ['1', '2', '3']:
            # Default folder path (can be configured)
            folder_path = input("Enter loan folders path (or press Enter for default): ").strip()
            if not folder_path:
                folder_path = r"C:\Users\ZacharyHada\OneDrive - Reliant Capital\Loan Docs Final"
            
            if not os.path.exists(folder_path):
                print(f"❌ Folder not found: {folder_path}")
                continue
            
            # Get processing limit
            max_folders = None
            if command == '1':
                while True:
                    try:
                        limit_input = input("How many loan folders to process? (Enter number): ").strip()
                        max_folders = int(limit_input)
                        if max_folders > 0:
                            break
                        else:
                            print("Please enter a positive number")
                    except ValueError:
                        print("Please enter a valid number")
            
            # For full validation pipeline, get LST file
            lst_file_path = None
            if command == '3':
                lst_file_path = input("Enter LST Excel file path (or press Enter to skip comparison): ").strip()
                if lst_file_path and not os.path.exists(lst_file_path):
                    print(f"⚠️ LST file not found: {lst_file_path}")
                    lst_file_path = None
            
            print(f"🚀 Processing loan documents from: {folder_path}")
            if lst_file_path:
                print(f"📊 LST comparison file: {lst_file_path}")
            
            # Run pipeline
            if command == '3':
                results = pipeline.run_validation_pipeline(folder_path, lst_file_path, max_folders)
            else:
                extraction_results = pipeline.process_loan_folders_dual_mode(folder_path, max_folders)
                
                if extraction_results:
                    # Save basic results
                    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
                    excel_file = f"loan_document_extraction_{timestamp}.xlsx"
                    
                    df = pd.DataFrame(extraction_results)
                    df.to_excel(excel_file, index=False)
                    
                    print(f"✅ Results saved: {excel_file}")
                    print(f"📊 Documents processed: {len(extraction_results)}")
                    
                    results = {"output_file": excel_file, "documents_extracted": len(extraction_results)}
                else:
                    print("❌ No documents were processed")
                    results = {"error": "No documents processed"}
            
            # Display results
            if "error" not in results:
                print("\n🎉 PROCESSING COMPLETED SUCCESSFULLY!")
                print(f"📄 Output file: {results.get('output_file', 'N/A')}")
                if "documents_extracted" in results:
                    print(f"📊 Documents extracted: {results['documents_extracted']}")
                if "folders_processed" in results:
                    print(f"📁 Folders processed: {results['folders_processed']}")
            else:
                print(f"❌ Processing failed: {results['error']}")
        
        elif command == '4':
            # Test schema extraction
            print("\n🧪 TESTING SCHEMA EXTRACTION...")
            
            test_cases = [
                {
                    "name": "Loan Agreement - Basic Fee Structure",
                    "document_type": "loan_agreement",
                    "text": """
                    LOAN AGREEMENT
                    
                    Recitals: Borrower desires to borrow $500,000 from Lender.
                    
                    Loan Fees and Expenses: A non-refundable loan fee of $20,000 shall be 
                    earned by Lender upon execution and due on the date hereof. A fee of 
                    $1,500 shall be due and payable by Borrower on the Maturity Date.
                    """
                },
                {
                    "name": "CAD - Construction Loan",
                    "document_type": "cad",
                    "text": """
                    CONSTRUCTION ADVANCE DEED
                    
                    Loan Amount: $1,000,000
                    Origination fee: 2.0%
                    Exit fee: 1.5%
                    
                    Extension Options: 2, 6-month extension options (1.0%)
                    Interest Rate: (6.25%) (fixed)
                    
                    Guarantor(s): John Smith and ABC LLC - Full Recourse Guarantee
                    """
                },
                {
                    "name": "Promissory Note - Floating Rate",
                    "document_type": "promissory_note",
                    "text": """
                    PROMISSORY NOTE
                    
                    Interest Rate: This Note bears interest at a floating rate equal to 
                    SOFR plus 3.50% per annum, with a floor rate of 6.25% per annum.
                    
                    Current SOFR Rate: 2.75%
                    """
                }
            ]
            
            for i, test_case in enumerate(test_cases, 1):
                print(f"\n{'='*50}")
                print(f"TEST {i}: {test_case['name']}")
                print(f"{'='*50}")
                
                result = pipeline.ai_processor.extract_with_dual_ai(
                    test_case['text'], test_case['document_type']
                )
                
                if "extraction_error" not in result:
                    print("✅ Extraction successful!")
                    for key, value in result.items():
                        if value is not None and value != "Not Found" and value != []:
                            print(f"  {key}: {value}")
                else:
                    print(f"❌ Extraction failed: {result['extraction_error']}")
            
            print("\n🧪 Schema testing completed")

if __name__ == "__main__":
    main()
