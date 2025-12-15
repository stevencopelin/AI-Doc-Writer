"""
Portfox Design Code Documentation Wrapper
Complete Python application for AI-powered code documentation generation

Installation:
pip install PySide6 requests python-docx reportlab

Usage:
python portfox_doc_wrapper.py
"""

import sys
import os
import json
import platform
from pathlib import Path
from typing import Dict, List
from datetime import datetime
import traceback

from PySide6.QtWidgets import (QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout, 
                             QPushButton, QLabel, QFileDialog, QProgressBar, QTextEdit, 
                             QMessageBox, QComboBox, QCheckBox, QLineEdit, QDialog, 
                             QTabWidget, QDoubleSpinBox)
from PySide6.QtCore import QThread, Signal, Qt
from PySide6.QtGui import QAction, QPixmap

import requests
from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.units import inch
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, PageBreak, Image
from reportlab.lib import colors
from docx import Document
from docx.shared import Pt, RGBColor
from docx.shared import Pt, RGBColor
from docx.enum.text import WD_ALIGN_PARAGRAPH
import base64
from io import BytesIO


class SettingsManager:
    def __init__(self):
        # Use proper path that works in bundled apps
        if getattr(sys, 'frozen', False):
            # Running as compiled executable
            if platform.system() == "Darwin":
                # macOS: Use Application Support
                app_support = Path.home() / "Library" / "Application Support" / "Portfox"
                app_support.mkdir(parents=True, exist_ok=True)
                self.settings_file = app_support / "settings.json"
            elif platform.system() == "Windows":
                # Windows: Use AppData
                app_data = Path(os.environ.get('APPDATA', Path.home()))
                portfox_dir = app_data / "Portfox"
                portfox_dir.mkdir(parents=True, exist_ok=True)
                self.settings_file = portfox_dir / "settings.json"
            else:
                # Linux: Use .config
                config_dir = Path.home() / ".config" / "portfox"
                config_dir.mkdir(parents=True, exist_ok=True)
                self.settings_file = config_dir / "settings.json"
        else:
            # Running as script - use current directory
            self.settings_file = Path("settings.json")
        
        self.default_settings = {
            "local_llm": {"enabled": False, "endpoint": "http://127.0.0.1:11434/api/chat", 
                         "model": "llama2", "temperature": 0.7},
            "external_ai": {"enabled": False, "provider": "OpenAI", "api_key": "",
                          "base_url": "https://api.openai.com/v1/chat/completions",
                          "model": "gpt-3.5-turbo", "temperature": 0.7}
        }
    
    def load_settings(self):
        if self.settings_file.exists():
            try:
                with open(self.settings_file, 'r') as f:
                    return json.load(f)
            except: pass
        return self.default_settings.copy()
    
    def save_settings(self, settings):
        try:
            with open(self.settings_file, 'w') as f:
                json.dump(settings, f, indent=4)
            return True
        except: return False
    
    def validate_settings(self, settings):
        local = settings.get("local_llm", {}).get("enabled", False)
        external = settings.get("external_ai", {}).get("enabled", False)
        if not local and not external:
            return False, "Enable at least one LLM option"
        if local and not settings["local_llm"].get("endpoint"):
            return False, "Local endpoint required"
        if external and not settings["external_ai"].get("api_key"):
            return False, "API key required"
        return True, "Valid"


class AIClient:
    def __init__(self, settings):
        self.local = settings.get("local_llm", {}).get("enabled", False)
        self.external = settings.get("external_ai", {}).get("enabled", False)
        if self.local:
            self.mode, self.cfg = "local", settings["local_llm"]
        elif self.external:
            self.mode, self.cfg = "external", settings["external_ai"]
        else:
            raise ValueError("No LLM enabled")
    
    def analyze_file(self, path, content):
        if len(content) > 8000:
            content = content[:8000] + "\n...(truncated)"
        prompt = f"""You are writing documentation for non-technical people. Explain what users see and do.

File: {path}

Write simple documentation answering these questions:

1. What does a user see on their screen?
2. What buttons, forms, or links can they click?
3. What happens when they interact with this page?
4. What is the purpose of this page or feature?

Write in simple English. No tables. No code terms. Just explain what users experience.

SUMMARY: Write 2-3 sentences explaining what users see and can do.

DETAILS: Write 3-5 short paragraphs describing:
- The visual elements users see (buttons, forms, images, text)
- What actions users can take (click, type, submit, etc.)
- What happens after each action (page loads, confirmation message, etc.)
- The overall purpose from a user's perspective

Code:
```
{content}
```"""
        
        try:
            resp = self._call_local() if self.mode == "local" else self._call_external()
            return self._parse(resp(prompt))
        except Exception as e:
            raise Exception(f"AI failed: {e}")
    
    def generate_user_flows(self, files_data):
        """Generate user journey flowcharts from analyzed files"""
        # Create a summary of all pages for context
        pages_summary = []
        for f in files_data:
            if f['path'].endswith(('.php', '.html', '.htm')):
                pages_summary.append(f"- {f['path']}: {f['summary'][:100]}")
        
        context = "\n".join(pages_summary[:20])  # Limit context
        
        prompt = f"""Based on these web pages, create user journey flowcharts using Mermaid syntax.

Pages in the application:
{context}

Create 2-3 flowcharts showing:
1. Main user journey (browsing to purchase)
2. Admin workflow (if admin pages exist)
3. Key features flow (search, cart, etc.)

Use this Mermaid format:
```mermaid
graph TD
    A[Start: Homepage] --> B[Browse Products]
    B --> C[View Product Details]
    C --> D[Add to Cart]
    D --> E[Checkout]
    E --> F[Payment]
    F --> G[Order Confirmation]
```

Return ONLY valid Mermaid code for each flowchart. Separate multiple flowcharts with:
---FLOWCHART---

Keep it simple and user-focused. Use clear labels like "User clicks...", "System shows...", etc."""

        try:
            resp = self._call_local() if self.mode == "local" else self._call_external()
            result = resp(prompt)
            # Split multiple flowcharts
            flowcharts = result.split('---FLOWCHART---')
            return [self._extract_mermaid(fc) for fc in flowcharts if 'graph' in fc.lower() or 'flowchart' in fc.lower()]
        except Exception as e:
            return []  # Return empty if fails
    
    def _extract_mermaid(self, text):
        """Extract clean Mermaid code from response"""
        import re
        # 1. Try to find content inside ```mermaid blocks
        match = re.search(r'```mermaid\s*(.*?)\s*```', text, re.DOTALL)
        if match:
            return match.group(1).strip()
        
        # 2. Try finding any code block
        match = re.search(r'```\s*(.*?)\s*```', text, re.DOTALL)
        if match:
            return match.group(1).strip()

        # 3. Strict Fallback: Look for the start of the definition
        # Matches "graph TD", "flowchart LR", etc.
        # Captures everything from there to the end or until a double newline
        match = re.search(r'((?:graph|flowchart)\s+[A-Za-z0-9]+.*)', text, re.DOTALL | re.IGNORECASE)
        if match:
             # Take the content, but beware of trailing conversational text which is hard to detect cleanly without a delimiter.
             # We'll assume the model puts the graph at the end or we just take what we found.
             return match.group(1).strip()
            
        # 4. Last resort: just strip potential markdown code syntax
        return text.replace('```mermaid', '').replace('```', '').strip()
    
    def render_mermaid_to_image(self, mermaid_code):
        """Render Mermaid code to PNG using mermaid.ink"""
        try:
            import base64
            import requests
            
            # Encode mermaid code to base64
            graphbytes = mermaid_code.encode("utf8")
            base64_bytes = base64.urlsafe_b64encode(graphbytes)
            base64_string = base64_bytes.decode("ascii")
            
            # Use ink service
            url =  "https://mermaid.ink/img/" + base64_string
            response = requests.get(url)
            
            if response.status_code == 200:
                return response.content
            return None
        except Exception as e:
            print(f"Mermaid render failed: {e}")
            return None

    def _call_local(self):
        def call(prompt):
            temp = max(0.8, self.cfg.get("temperature", 0.7))
            r = requests.post(self.cfg["endpoint"], json={
                "model": self.cfg["model"],
                "messages": [{"role": "user", "content": prompt}],
                "stream": False,
                "options": {"temperature": temp, "top_p": 0.9, "repeat_penalty": 1.1}
            }, timeout=120)
            r.raise_for_status()
            d = r.json()
            return d.get("message", {}).get("content") or d["choices"][0]["message"]["content"]
        return call
    
    def _call_external(self):
        def call(prompt):
            h = {"Content-Type": "application/json"}
            prov = self.cfg["provider"]
            if prov in ["OpenAI", "DeepSeek"]:
                h["Authorization"] = f"Bearer {self.cfg['api_key']}"
            elif prov == "Anthropic":
                h["x-api-key"] = self.cfg["api_key"]
                h["anthropic-version"] = "2023-06-01"
            
            if prov == "Anthropic":
                payload = {"model": self.cfg["model"], "max_tokens": 2000,
                          "messages": [{"role": "user", "content": prompt}]}
            else:
                payload = {"model": self.cfg["model"], "temperature": self.cfg["temperature"],
                          "messages": [{"role": "user", "content": prompt}], "max_tokens": 2000}
            
            r = requests.post(self.cfg["base_url"], headers=h, json=payload, timeout=120)
            r.raise_for_status()
            d = r.json()
            if prov == "Anthropic":
                return d["content"][0]["text"]
            return d["choices"][0]["message"]["content"]
        return call
    
    def _parse(self, txt):
        if "SUMMARY:" in txt:
            parts = txt.split("DETAILS:", 1)
            summ = parts[0].replace("SUMMARY:", "").strip()
            det = parts[1].strip() if len(parts) > 1 else ""
        else:
            lines = txt.strip().split("\n\n")
            summ = lines[0] if lines else txt
            det = "\n\n".join(lines[1:]) if len(lines) > 1 else txt
        return {"summary": summ or "No summary", "details": det or txt}


class FileGrouper:
    """Groups files by category for better organization"""
    
    CATEGORIES = {
        "User Pages": [".php", ".html", ".htm"],
        "Admin Pages": ["admin/"],
        "API Endpoints": ["api/", "/api."],
        "JavaScript": [".js"],
        "Stylesheets": [".css"],
        "Configuration": ["config/", "composer.json", "package.json"],
        "Templates": ["templates/", "views/", "partials/"],
        "Models & Data": ["models/", "src/"],
        "Other Files": []
    }
    
    @staticmethod
    def categorize_file(file_path: str) -> str:
        """Determine which category a file belongs to"""
        path_lower = file_path.lower()
        
        # Check specific patterns first
        if "admin/" in path_lower and path_lower.endswith((".php", ".html")):
            return "Admin Pages"
        
        if "api/" in path_lower or "/api." in path_lower:
            return "API Endpoints"
        
        if "config/" in path_lower or path_lower.endswith(("composer.json", "package.json")):
            return "Configuration"
        
        if any(x in path_lower for x in ["templates/", "views/", "partials/"]):
            return "Templates"
        
        if any(x in path_lower for x in ["models/", "src/"]):
            return "Models & Data"
        
        # Check by extension
        if path_lower.endswith(".js"):
            return "JavaScript"
        
        if path_lower.endswith(".css"):
            return "Stylesheets"
        
        if path_lower.endswith((".php", ".html", ".htm")):
            return "User Pages"
        
        return "Other Files"
    
    @staticmethod
    def group_files(files: List[Dict]) -> Dict[str, List[Dict]]:
        """Group files into categories"""
        grouped = {cat: [] for cat in FileGrouper.CATEGORIES.keys()}
        
        for file_info in files:
            category = FileGrouper.categorize_file(file_info["path"])
            grouped[category].append(file_info)
        
        # Remove empty categories
        return {k: v for k, v in grouped.items() if v}


class CodeScanner:
    EXTS = {'.razor', '.cs', '.cshtml', '.js', '.ts', '.html', '.css', '.php', '.py', '.json', '.xml', '.yaml', '.yml'}
    
    def __init__(self, ai):
        self.ai = ai
    
    def scan_directory(self, directory, prog_cb=None, log_cb=None):
        path = Path(directory)
        files = [f for ext in self.EXTS for f in path.rglob(f"*{ext}")]
        total = len(files)
        
        if log_cb: log_cb(f"Found {total} files in '{path.name}'")
        
        results = {"project_name": path.name, "project_path": str(path),
                  "scan_date": datetime.now().strftime("%Y-%m-%d %H:%M:%S"), "files": []}
        
        for i, fp in enumerate(files):
            try:
                rel = fp.relative_to(path)
                if log_cb: log_cb(f"Analyzing: {rel}")
                
                try:
                    content = fp.read_text(encoding='utf-8')
                except:
                    content = fp.read_text(encoding='latin-1')
                
                analysis = self.ai.analyze_file(str(rel), content)
                results["files"].append({
                    "path": str(rel),
                    "summary": analysis["summary"],
                    "details": analysis["details"],
                    "extension": fp.suffix,
                    "screenshot_note": f"[Screenshot recommended for {rel}]" if self._needs_screenshot(str(rel)) else ""
                })
                
                if prog_cb: prog_cb(int((i+1)/total*100))
            except Exception as e:
                if log_cb: log_cb(f"Error: {rel}: {e}")
        
        # Generate user flow diagrams after analyzing all files
        if log_cb: log_cb("Generating user journey flowcharts...")
        try:
            flowcharts = self.ai.generate_user_flows(results["files"])
            results["flowcharts"] = flowcharts
            if log_cb: log_cb(f"Generated {len(flowcharts)} flowchart(s)")
        except Exception as e:
            if log_cb: log_cb(f"Note: Could not generate flowcharts: {e}")
            results["flowcharts"] = []
        
        if log_cb: log_cb(f"Complete! {len(results['files'])}/{total} files")
        return results
    
    def _needs_screenshot(self, path: str) -> bool:
        """Determine if a file would benefit from screenshots"""
        path_lower = path.lower()
        # Pages and templates should have screenshots
        return (path_lower.endswith(('.php', '.html', '.htm')) and 
                not any(x in path_lower for x in ['config/', 'includes/']))


class PDFExporter:
    def export(self, data, path, ai_client=None):
        doc = SimpleDocTemplate(path, pagesize=letter, leftMargin=0.75*inch, rightMargin=0.75*inch)
        story, styles = [], getSampleStyleSheet()
        
        title_style = ParagraphStyle('Title', parent=styles['Heading1'], fontSize=24,
                                     textColor=colors.HexColor('#2c3e50'), spaceAfter=30, alignment=1)
        
        category_style = ParagraphStyle('Category', parent=styles['Heading1'], fontSize=18,
                                       textColor=colors.HexColor('#34495e'), spaceAfter=20,
                                       spaceBefore=20, borderPadding=10,
                                       backColor=colors.HexColor('#ecf0f1'))
        
        # Title page
        story.append(Paragraph("Code Documentation", title_style))
        story.append(Spacer(1, 0.3*inch))
        story.append(Paragraph(f"Project: {data['project_name']}", styles['Heading2']))
        story.append(Paragraph(f"Generated: {data['scan_date']}", styles['Normal']))
        story.append(Paragraph(f"Total Files: {len(data['files'])}", styles['Normal']))
        story.append(PageBreak())
        
        # User Journey Flowcharts (if available)
        if data.get('flowcharts'):
            story.append(Paragraph("User Journey Flowcharts", title_style))
            story.append(Spacer(1, 0.2*inch))
            
            for i, flowchart in enumerate(data['flowcharts'], 1):
                story.append(Paragraph(f"Flow {i}", styles['Heading2']))
                
                # Try to render image
                img_data = None
                if ai_client:
                    img_data = ai_client.render_mermaid_to_image(flowchart)
                
                if img_data:
                    # Embed image
                    img = Image(BytesIO(img_data))
                    
                    # Smart scaling
                    # Frame reported as ~492pt x 636pt
                    # We typically want some safety buffer.
                    # 6.5 inch = 468pt (tight width)
                    # 8 inch = 576pt (safe height)
                    
                    max_width = 6.25 * inch 
                    max_height = 8 * inch
                    
                    img_w = img.drawWidth
                    img_h = img.drawHeight
                    
                    # 1. Fit to Width
                    if img_w > max_width:
                        ratio = max_width / img_w
                        img_w *= ratio
                        img_h *= ratio
                    
                    # 2. Fit to Height (if still too tall)
                    if img_h > max_height:
                        ratio = max_height / img_h
                        img_w *= ratio
                        img_h *= ratio
                        
                    img.drawWidth = img_w
                    img.drawHeight = img_h
                    
                    story.append(Paragraph("<b>Visual Flowchart:</b>", styles['Normal']))
                    story.append(Spacer(1, 0.1*inch))
                    story.append(img)
                    story.append(Spacer(1, 0.1*inch))
                else:
                    # Create a box with the Mermaid code (Fallback)
                    mermaid_style = ParagraphStyle('Mermaid', parent=styles['Code'],
                                                  fontSize=9, leftIndent=20, rightIndent=20,
                                                  backColor=colors.HexColor('#f8f9fa'),
                                                  borderPadding=10, borderColor=colors.HexColor('#dee2e6'),
                                                  borderWidth=1)
                    
                    story.append(Paragraph("<b>Visual Flowchart (Code View):</b>", styles['Normal']))
                    story.append(Spacer(1, 0.1*inch))
                    
                    # Add note about viewing
                    note_style = ParagraphStyle('Note', parent=styles['Normal'],
                                              fontSize=9, textColor=colors.HexColor('#6c757d'),
                                              italic=True)
                    story.append(Paragraph("📊 View this flowchart at: https://mermaid.live or paste the code below into any Mermaid viewer", note_style))
                    story.append(Spacer(1, 0.1*inch))
                    
                    # Add the Mermaid code in a styled box
                    clean_mermaid = self._escape_xml(flowchart)
                    story.append(Paragraph(f"<font face='Courier'>{clean_mermaid}</font>", mermaid_style))
                
                story.append(Spacer(1, 0.3*inch))
            
            story.append(PageBreak())
        
        # Group files
        grouped = FileGrouper.group_files(data['files'])
        
        # Table of contents
        story.append(Paragraph("Table of Contents", title_style))
        story.append(Spacer(1, 0.2*inch))
        
        for category, files in grouped.items():
            story.append(Paragraph(category, styles['Heading3']))
            for file_info in files:
                toc_text = f"• {self._escape_xml(file_info['path'])}"
                story.append(Paragraph(toc_text, styles['Normal']))
            story.append(Spacer(1, 0.1*inch))
        
        story.append(PageBreak())
        
        # File documentation by category
        for category, files in grouped.items():
            story.append(Paragraph(category, category_style))
            story.append(Spacer(1, 0.2*inch))
            
            for file_info in files:
                # File header
                story.append(Paragraph(self._escape_xml(file_info['path']), styles['Heading2']))
                story.append(Spacer(1, 0.1*inch))
                
                # Screenshot note
                if file_info.get('screenshot_note'):
                    screenshot_style = ParagraphStyle('Screenshot', parent=styles['Normal'],
                                                     textColor=colors.HexColor('#3498db'),
                                                     fontSize=9, italic=True)
                    story.append(Paragraph("📷 " + file_info['screenshot_note'], screenshot_style))
                    story.append(Spacer(1, 0.05*inch))
                
                # Summary
                story.append(Paragraph("<b>What Users See:</b>", styles['Normal']))
                story.append(Paragraph(self._escape_xml(file_info['summary']), styles['Normal']))
                story.append(Spacer(1, 0.1*inch))
                
                # Details
                details = self._sanitize_for_pdf(file_info['details'])
                story.append(Paragraph("<b>User Experience:</b>", styles['Normal']))
                story.append(Paragraph(details, styles['Normal']))
                story.append(Spacer(1, 0.3*inch))
            
            story.append(PageBreak())
        
        doc.build(story)
    
    def _escape_xml(self, text):
        return (text.replace('&', '&amp;').replace('<', '&lt;').replace('>', '&gt;')
                   .replace('"', '&quot;').replace("'", '&apos;'))
    
    def _sanitize_for_pdf(self, text):
        text = text.replace('\u2013', '-').replace('\u2014', '-').replace('\u2011', '-')
        text = text.replace('\u2022', '*').replace('\u2019', "'")
        text = text.replace('\u201c', '"').replace('\u201d', '"')
        text = self._escape_xml(text)
        text = ' '.join(text.split('\n'))
        while '  ' in text:
            text = text.replace('  ', ' ')
        return text.strip()


class DOCXExporter:
    def export(self, data, path, ai_client=None):
        doc = Document()
        
        # Title page
        t = doc.add_heading('Code Documentation', 0)
        t.alignment = WD_ALIGN_PARAGRAPH.CENTER
        doc.add_paragraph(f"Project: {data['project_name']}")
        doc.add_paragraph(f"Generated: {data['scan_date']}")
        doc.add_paragraph(f"Total Files: {len(data['files'])}")
        doc.add_page_break()
        
        # User Journey Flowcharts (if available)
        if data.get('flowcharts'):
            doc.add_heading('User Journey Flowcharts', 1)
            
            info_para = doc.add_paragraph()
            info_run = info_para.add_run(
                "📊 These flowcharts show how users navigate through the application. "
            )
            info_run.font.color.rgb = RGBColor(108, 117, 125)
            info_run.font.size = Pt(10)
            info_run.italic = True
            
            doc.add_paragraph()
            
            for i, flowchart in enumerate(data['flowcharts'], 1):
                doc.add_heading(f'Flow {i}', 2)
                
                # Try to render image
                img_data = None
                if ai_client:
                    img_data = ai_client.render_mermaid_to_image(flowchart)
                
                if img_data:
                    # Embed image
                    # Docx add_picture accepts file-like object
                    try:
                        doc.add_picture(BytesIO(img_data), width=Pt(460)) # Approx 6.4 inches
                        doc.add_paragraph() # Spacer
                    except Exception as e:
                        print(f"Error embedding image: {e}")
                        # Fallback if image fails
                        code_para = doc.add_paragraph()
                        code_run = code_para.add_run(flowchart)
                        code_run.font.name = 'Courier New'
                        code_run.font.size = Pt(9)
                        code_para.style = 'No Spacing'
                else:
                    # Code Fallback
                    info_para = doc.add_paragraph()
                    info_run = info_para.add_run(
                        "Copy the Mermaid code below and paste it into https://mermaid.live to view the visual diagram."
                    )
                    info_run.font.color.rgb = RGBColor(108, 117, 125)
                    info_run.font.size = Pt(9)
                    info_run.italic = True
                    
                    code_para = doc.add_paragraph()
                    code_run = code_para.add_run(flowchart)
                    code_run.font.name = 'Courier New'
                    code_run.font.size = Pt(9)
                    code_para.style = 'No Spacing'
                
                doc.add_paragraph()
            
            doc.add_page_break()
        
        # Group files
        grouped = FileGrouper.group_files(data['files'])
        
        # Table of contents
        doc.add_heading('Table of Contents', 1)
        for category, files in grouped.items():
            doc.add_heading(category, 2)
            for file_info in files:
                doc.add_paragraph(f"• {file_info['path']}", style='List Bullet')
        doc.add_page_break()
        
        # File documentation by category
        for category, files in grouped.items():
            # Category heading with background
            cat_heading = doc.add_heading(category, 1)
            cat_heading_format = cat_heading.runs[0].font
            cat_heading_format.color.rgb = RGBColor(52, 73, 94)
            
            for file_info in files:
                # File heading
                doc.add_heading(file_info['path'], 2)
                
                # Screenshot note
                if file_info.get('screenshot_note'):
                    screenshot_p = doc.add_paragraph()
                    run = screenshot_p.add_run("📷 " + file_info['screenshot_note'])
                    run.font.color.rgb = RGBColor(52, 152, 219)
                    run.font.size = Pt(9)
                    run.italic = True
                
                # Summary
                summary_para = doc.add_paragraph()
                summary_para.add_run('What Users See: ').bold = True
                summary_para.add_run(file_info['summary'])
                
                # Details
                details_para = doc.add_paragraph()
                details_para.add_run('User Experience: ').bold = True
                details_para.add_run('\n' + file_info['details'])
                
                doc.add_paragraph()  # Spacer
            
            doc.add_page_break()
        
        doc.save(path)


class DocumentationWorker(QThread):
    progress, log, finished = Signal(int), Signal(str), Signal(bool, str)
    
    def __init__(self, proj_dir, fmt, settings):
        super().__init__()
        self.proj_dir, self.fmt, self.settings = proj_dir, fmt, settings
    
    def run(self):
        try:
            self.log.emit("Initializing AI...")
            ai = AIClient(self.settings)
            self.log.emit("Scanning project...")
            scanner = CodeScanner(ai)
            results = scanner.scan_directory(self.proj_dir, self.progress.emit, self.log.emit)
            
            if not results["files"]:
                self.finished.emit(False, "No files found")
                return
            
            self.log.emit("Grouping files by category...")
            ts = datetime.now().strftime("%Y%m%d_%H%M%S")
            if self.fmt == "PDF":
                fname = f"{results['project_name']}_doc_{ts}.pdf"
                out = str(Path(self.proj_dir) / fname)
                self.log.emit(f"Generating PDF: {out}")
                PDFExporter().export(results, out, ai)
            else:
                fname = f"{results['project_name']}_doc_{ts}.docx"
                out = str(Path(self.proj_dir) / fname)
                self.log.emit(f"Generating DOCX: {out}")
                DOCXExporter().export(results, out, ai)
            
            self.log.emit(f"✓ Success! Output: {out}")
            self.finished.emit(True, out)
        except Exception as e:
            self.log.emit(f"Error: {e}\n{traceback.format_exc()}")
            self.finished.emit(False, str(e))


class SettingsDialog(QDialog):
    def __init__(self, mgr, parent=None):
        super().__init__(parent)
        self.mgr, self.settings = mgr, mgr.load_settings()
        self.setWindowTitle("Settings")
        self.setMinimumSize(600, 500)
        
        layout = QVBoxLayout()
        tabs = QTabWidget()
        tabs.addTab(self.create_local_tab(), "Local LLM")
        tabs.addTab(self.create_external_tab(), "External AI")
        layout.addWidget(tabs)
        
        btns = QHBoxLayout()
        save = QPushButton("Save")
        save.clicked.connect(self.save)
        cancel = QPushButton("Cancel")
        cancel.clicked.connect(self.reject)
        btns.addStretch()
        btns.addWidget(save)
        btns.addWidget(cancel)
        layout.addLayout(btns)
        self.setLayout(layout)
    
    def create_local_tab(self):
        w, l = QWidget(), QVBoxLayout()
        self.local_en = QCheckBox("Enable Local LLM")
        self.local_en.setChecked(self.settings["local_llm"]["enabled"])
        l.addWidget(self.local_en)
        
        l.addWidget(QLabel("Endpoint:"))
        self.local_ep = QLineEdit(self.settings["local_llm"]["endpoint"])
        l.addWidget(self.local_ep)
        
        l.addWidget(QLabel("Model (Recommended: deepseek-coder-v2):"))
        self.local_mod = QLineEdit(self.settings["local_llm"]["model"])
        l.addWidget(self.local_mod)
        
        l.addWidget(QLabel("Temperature:"))
        self.local_temp = QDoubleSpinBox()
        self.local_temp.setRange(0, 1)
        self.local_temp.setSingleStep(0.1)
        self.local_temp.setValue(self.settings["local_llm"]["temperature"])
        l.addWidget(self.local_temp)
        
        # Recommendation box
        rec = QLabel("Â💡 <b>Recommended Models:</b><br>"
                    "• deepseek-coder-v2 (best for code documentation)<br>"
                    "• qwen2.5-coder:14b<br>"
                    "• llama3.1:70b")
        rec.setStyleSheet("background: #e8f4f8; color: #2c3e50; padding: 10px; border-radius: 5px; margin-top: 10px;")
        rec.setWordWrap(True)
        l.addWidget(rec)
        
        l.addStretch()
        w.setLayout(l)
        return w
    
    def create_external_tab(self):
        w, l = QWidget(), QVBoxLayout()
        self.ext_en = QCheckBox("Enable External AI")
        self.ext_en.setChecked(self.settings["external_ai"]["enabled"])
        l.addWidget(self.ext_en)
        l.addWidget(QLabel("Provider:"))
        self.ext_prov = QComboBox()
        self.ext_prov.addItems(["OpenAI", "DeepSeek", "Anthropic", "Google", "Custom"])
        self.ext_prov.setCurrentText(self.settings["external_ai"]["provider"])
        self.ext_prov.currentTextChanged.connect(self.prov_changed)
        l.addWidget(self.ext_prov)
        l.addWidget(QLabel("API Key:"))
        self.ext_key = QLineEdit(self.settings["external_ai"]["api_key"])
        self.ext_key.setEchoMode(QLineEdit.EchoMode.Password)
        l.addWidget(self.ext_key)
        l.addWidget(QLabel("Base URL:"))
        self.ext_url = QLineEdit(self.settings["external_ai"]["base_url"])
        l.addWidget(self.ext_url)
        l.addWidget(QLabel("Model:"))
        self.ext_mod = QLineEdit(self.settings["external_ai"]["model"])
        l.addWidget(self.ext_mod)
        l.addWidget(QLabel("Temperature:"))
        self.ext_temp = QDoubleSpinBox()
        self.ext_temp.setRange(0, 1)
        self.ext_temp.setSingleStep(0.1)
        self.ext_temp.setValue(self.settings["external_ai"]["temperature"])
        l.addWidget(self.ext_temp)
        l.addStretch()
        w.setLayout(l)
        return w
    
    def prov_changed(self, p):
        defaults = {
            "OpenAI": ("https://api.openai.com/v1/chat/completions", "gpt-3.5-turbo"),
            "DeepSeek": ("https://api.deepseek.com/v1/chat/completions", "deepseek-chat"),
            "Anthropic": ("https://api.anthropic.com/v1/messages", "claude-3-5-sonnet-20241022"),
            "Google": ("https://generativelanguage.googleapis.com/v1/models/gemini-pro:generateContent", "gemini-pro")
        }
        if p in defaults:
            self.ext_url.setText(defaults[p][0])
            self.ext_mod.setText(defaults[p][1])
    
    def save(self):
        new = {
            "local_llm": {"enabled": self.local_en.isChecked(), "endpoint": self.local_ep.text(),
                         "model": self.local_mod.text(), "temperature": self.local_temp.value()},
            "external_ai": {"enabled": self.ext_en.isChecked(), "provider": self.ext_prov.currentText(),
                          "api_key": self.ext_key.text(), "base_url": self.ext_url.text(),
                          "model": self.ext_mod.text(), "temperature": self.ext_temp.value()}
        }
        valid, msg = self.mgr.validate_settings(new)
        if not valid:
            QMessageBox.warning(self, "Error", msg)
            return
        if self.mgr.save_settings(new):
            QMessageBox.information(self, "Success", "Settings saved!")
            self.accept()


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.mgr = SettingsManager()
        self.worker = None
        self.setWindowTitle("Portfox Design Code Doc Writer")
        self.setMinimumSize(900, 700)
        
        menu = self.menuBar()
        file_menu = menu.addMenu("File")
        settings_act = QAction("Settings", self)
        settings_act.triggered.connect(self.open_settings)
        file_menu.addAction(settings_act)
        exit_act = QAction("Exit", self)
        exit_act.triggered.connect(self.close)
        file_menu.addAction(exit_act)
        
        central = QWidget()
        self.setCentralWidget(central)
        layout = QVBoxLayout()
        
        title = QLabel("Code Documentation Generator")
        title.setStyleSheet("font-size: 20px; font-weight: bold; margin: 10px;")
        layout.addWidget(title)
        
        layout.addWidget(title)
        
        # Header Layout (Description + Branding Icon)
        header_layout = QHBoxLayout()
        
        desc = QLabel("Generate user-friendly documentation organized by file type with screenshot notes")
        desc.setStyleSheet("color: #666; margin-bottom: 10px;")
        desc.setWordWrap(True)
        header_layout.addWidget(desc, stretch=1)
        
        # Branding Icon
        if os.path.exists("icon.icns"):
            icon_label = QLabel()
            pixmap = QPixmap("icon.icns")
            if not pixmap.isNull():
                pixmap = pixmap.scaled(64, 64, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation)
                icon_label.setPixmap(pixmap)
                icon_label.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignBottom)
                # Add some margin usually, but layout handles it.
                header_layout.addWidget(icon_label)
        
        layout.addLayout(header_layout)
        
        fl = QHBoxLayout()
        fl.addWidget(QLabel("Project:"))
        self.folder = QLineEdit()
        fl.addWidget(self.folder)
        browse = QPushButton("Browse")
        browse.clicked.connect(self.select_folder)
        fl.addWidget(browse)
        layout.addLayout(fl)
        
        fmt = QHBoxLayout()
        fmt.addWidget(QLabel("Format:"))
        self.format = QComboBox()
        self.format.addItems(["PDF", "DOCX"])
        fmt.addWidget(self.format)
        fmt.addStretch()
        layout.addLayout(fmt)
        
        self.gen_btn = QPushButton("Generate Documentation")
        self.gen_btn.setStyleSheet("padding: 10px; font-size: 14px; font-weight: bold;")
        self.gen_btn.clicked.connect(self.generate)
        layout.addWidget(self.gen_btn)
        
        self.progress = QProgressBar()
        self.progress.setVisible(False)
        layout.addWidget(self.progress)
        
        layout.addWidget(QLabel("Log:"))
        self.log = QTextEdit()
        self.log.setReadOnly(True)
        self.log.setStyleSheet("background: #1e1e1e; color: #d4d4d4; font-family: 'Courier New';")
        layout.addWidget(self.log)
        
        central.setLayout(layout)
    
    def open_settings(self):
        dlg = SettingsDialog(self.mgr, self)
        dlg.exec()
    
    def select_folder(self):
        folder = QFileDialog.getExistingDirectory(self, "Select Project Folder")
        if folder:
            self.folder.setText(folder)
    
    def generate(self):
        if not self.folder.text():
            QMessageBox.warning(self, "Error", "Select project folder")
            return
        
        self.gen_btn.setEnabled(False)
        self.progress.setVisible(True)
        self.progress.setValue(0)
        self.log.clear()
        
        self.worker = DocumentationWorker(self.folder.text(), self.format.currentText(), self.mgr.load_settings())
        self.worker.progress.connect(self.progress.setValue)
        self.worker.log.connect(self.log.append)
        self.worker.finished.connect(self.finished)
        self.worker.start()
    
    def finished(self, success, msg):
        self.gen_btn.setEnabled(True)
        self.progress.setVisible(False)
        if success:
            QMessageBox.information(self, "Success", f"Documentation generated!\n\nSaved to: {msg}")
        else:
            QMessageBox.critical(self, "Error", f"Failed:\n{msg}")


if __name__ == "__main__":
    app = QApplication(sys.argv)
    window = MainWindow()
    window.show()
    sys.exit(app.exec())
