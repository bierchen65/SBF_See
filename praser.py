#!/usr/bin/env python3
"""
Script zum Parsen von Prüfungsfragen aus HTML und speichern als JSON
Die richtige Antwort ist immer a)
Inklusive Unterstützung für eingebettete Bilder/Symbole.
"""

import json
import re
from pathlib import Path
from bs4 import BeautifulSoup


def parse_html_questions(html_file_path):
    """
    Parst HTML-Datei und extrahiert Fragen mit Antworten sowie Bildern.
    
    Args:
        html_file_path: Pfad zur HTML-Datei
        
    Returns:
        Liste mit Fragen-Diktionären
    """
    
    # HTML-Datei einlesen
    with open(html_file_path, 'r', encoding='utf-8') as f:
        html_content = f.read()
    
    soup = BeautifulSoup(html_content, 'html.parser')
    
    questions = []
    
    # Alle Paragraphen finden
    paragraphs = soup.find_all('p')
    
    for para in paragraphs:
        text = para.get_text(strip=True)
        
        # Nach Fragen-Muster suchen (z.B. "4. Wie lang ist...")
        # Wir prüfen nur den Anfang des Paragraphs, da Bilder danach kommen können
        match = re.match(r'^(\d+)\.\s+(.+)$', text) or re.match(r'^(\d+)\.(.+)$', text)
        
        # Falls der Text durch ein direkt folgendes Bild im selben Tag unterbrochen wird
        # oder das <p> nur die Nummer enthält, nehmen wir den reinen Textstart
        if not match and re.match(r'^(\d+)\.', text):
            match = re.match(r'^(\d+)\.(.*)$', text)
            
        if match:
            question_num = int(match.group(1))
            question_text = match.group(2).strip()
            
            # Die nächste ol (ordered list) mit Antworten finden
            ol = para.find_next('ol')
            
            if ol:
                # --- BILDER-SUCHE ---
                # Wir suchen alle <img> Tags zwischen dem aktuellen Fragen-Paragraph
                # und der dazugehörigen Antwortliste (<ol>)
                images = []
                current_element = para
                
                while current_element and current_element != ol:
                    # Wenn das aktuelle Element ein Tag ist, suche darin nach Bildern
                    if hasattr(current_element, 'find_all'):
                        for img in current_element.find_all('img'):
                            img_src = img.get('src', '')
                            img_title = img.get('title', img.get('alt', 'Bild'))
                            if img_src:
                                images.append({
                                    'url': img_src,
                                    'title': img_title
                                })
                    
                    # Zum nächsten Element auf gleicher oder tieferer Ebene springen
                    current_element = current_element.next_element
                
                # --- FRAGENTEXT ERWEITERN (Optional) ---
                # Falls du die Bilder direkt im Text als Platzhalter/Beschreibung haben willst:
                if images:
                    img_descriptions = [f"[{img['title']}]" for img in images]
                    # Verhindert unschöne Formatierungen, falls der Text leer war
                    if question_text:
                        question_text += " " + " ".join(img_descriptions)
                    else:
                        question_text = " ".join(img_descriptions)
                
                # --- ANTWORTEN PARSEN ---
                answers = []
                list_items = ol.find_all('li')
                
                for idx, li in enumerate(list_items):
                    answer_text = li.get_text(strip=True)
                    answer_text = answer_text.replace('\n', ' ').strip()
                    answers.append({
                        'letter': chr(97 + idx),  # a, b, c, d
                        'text': answer_text
                    })
                
                # Frage zum Dictionary hinzufügen
                question_dict = {
                    'id': question_num,
                    'question': question_text.strip(),
                    'images': images,  # Hier hast du die sauberen URLs + Titel separat
                    'answers': answers,
                    'correct_answer': 'a',
                    'category': 'Basisfragen'
                }
                
                # Duplikate durch eventuell doppelt gematchte <p> Tags verhindern
                if not any(q['id'] == question_num for q in questions):
                    questions.append(question_dict)
    
    return questions


def save_as_json(questions, output_file_path):
    with open(output_file_path, 'w', encoding='utf-8') as f:
        json.dump(questions, f, ensure_ascii=False, indent=2)
    print(f"✓ {len(questions)} Fragen in {output_file_path} gespeichert")


def save_as_csv(questions, output_file_path):
    import csv
    with open(output_file_path, 'w', newline='', encoding='utf-8') as f:
        writer = csv.writer(f, delimiter='|')
        writer.writerow(['ID', 'Frage', 'Bilder-URLs', 'Antwort A', 'Antwort B', 'Antwort C', 'Antwort D', 'Richtig', 'Kategorie'])
        
        for q in questions:
            img_urls = ",".join([img['url'] for img in q['images']])
            row = [
                q['id'],
                q['question'],
                img_urls,
                q['answers'][0]['text'] if len(q['answers']) > 0 else '',
                q['answers'][1]['text'] if len(q['answers']) > 1 else '',
                q['answers'][2]['text'] if len(q['answers']) > 2 else '',
                q['answers'][3]['text'] if len(q['answers']) > 3 else '',
                q['correct_answer'],
                q['category']
            ]
            writer.writerow(row)
    
    print(f"✓ {len(questions)} Fragen in {output_file_path} gespeichert")


def main():
    import sys
    if len(sys.argv) > 1:
        html_input = sys.argv[1]
    else:
        for candidate in ['basisfragen.html']:
        # for candidate in ['Spezifische Fragen See.html']:
            if Path(candidate).exists():
                html_input = candidate
                break
        else:
            html_input = 'questions.html'
    
    base_name = Path(html_input).stem
    json_output = f'{base_name}.json'
    csv_output = f'{base_name}.csv'
    
    try:
        if not Path(html_input).exists():
            print(f"Fehler: Datei '{html_input}' nicht gefunden!")
            return
        
        print(f"Parsing {html_input}...")
        questions = parse_html_questions(html_input)
        
        if not questions:
            print("Keine Fragen gefunden! HTML-Format überprüfen.")
            return
        
        save_as_json(questions, json_output)
        save_as_csv(questions, csv_output)
        
        print("\n" + "="*50)
        print(f"Verarbeitung abgeschlossen! Gesamt Fragen: {len(questions)}")
        print("="*50)
        
    except Exception as e:
        print(f"Fehler beim Parsing: {e}")
        import traceback
        traceback.print_exc()


if __name__ == '__main__':
    main()


# #!/usr/bin/env python3
# """
# Script zum Parsen von Prüfungsfragen aus HTML und speichern als JSON
# Die richtige Antwort ist immer a)
# """

# import json
# import re
# from pathlib import Path
# from bs4 import BeautifulSoup


# def parse_html_questions(html_file_path):
#     """
#     Parst HTML-Datei und extrahiert Fragen mit Antworten.
    
#     Args:
#         html_file_path: Pfad zur HTML-Datei
        
#     Returns:
#         Liste mit Fragen-Diktionären
#     """
    
#     # HTML-Datei einlesen
#     with open(html_file_path, 'r', encoding='utf-8') as f:
#         html_content = f.read()
    
#     soup = BeautifulSoup(html_content, 'html.parser')
    
#     questions = []
    
#     # Alle Paragraphen mit Fragennummern finden
#     paragraphs = soup.find_all('p')
    
#     for para in paragraphs:
#         text = para.get_text(strip=True)
        
#         # Nach Fragen-Muster suchen (z.B. "1. Was ist...")
#         match = re.match(r'^(\d+)\.\s+(.+)$', text)
        
#         if match:
#             question_num = int(match.group(1))
#             question_text = match.group(2)
            
#             # Die nächste ol (ordered list) mit Antworten finden
#             ol = para.find_next('ol')
            
#             if ol:
#                 answers = []
#                 list_items = ol.find_all('li')
                
#                 for idx, li in enumerate(list_items):
#                     answer_text = li.get_text(strip=True)
#                     # Entferne <br> Tags vorher
#                     answer_text = answer_text.replace('\n', ' ').strip()
#                     answers.append({
#                         'letter': chr(97 + idx),  # a, b, c, d
#                         'text': answer_text
#                     })
                
#                 # Frage zum Dictionary hinzufügen
#                 question_dict = {
#                     'id': question_num,
#                     'question': question_text,
#                     'answers': answers,
#                     'correct_answer': 'a',  # Die richtige Antwort ist immer a)
#                     'category': 'Basisfragen'  # Kann angepasst werden
#                 }
                
#                 questions.append(question_dict)
    
#     return questions


# def save_as_json(questions, output_file_path):
#     """
#     Speichert Fragen als JSON-Datei.
    
#     Args:
#         questions: Liste mit Fragen-Diktionären
#         output_file_path: Pfad zur Output-JSON-Datei
#     """
#     with open(output_file_path, 'w', encoding='utf-8') as f:
#         json.dump(questions, f, ensure_ascii=False, indent=2)
    
#     print(f"✓ {len(questions)} Fragen in {output_file_path} gespeichert")


# def save_as_csv(questions, output_file_path):
#     """
#     Speichert Fragen als CSV-Datei (alternative Format).
    
#     Args:
#         questions: Liste mit Fragen-Diktionären
#         output_file_path: Pfad zur Output-CSV-Datei
#     """
#     import csv
    
#     with open(output_file_path, 'w', newline='', encoding='utf-8') as f:
#         writer = csv.writer(f, delimiter='|')
        
#         # Header
#         writer.writerow(['ID', 'Frage', 'Antwort A', 'Antwort B', 'Antwort C', 'Antwort D', 'Richtig', 'Kategorie'])
        
#         for q in questions:
#             row = [
#                 q['id'],
#                 q['question'],
#                 q['answers'][0]['text'] if len(q['answers']) > 0 else '',
#                 q['answers'][1]['text'] if len(q['answers']) > 1 else '',
#                 q['answers'][2]['text'] if len(q['answers']) > 2 else '',
#                 q['answers'][3]['text'] if len(q['answers']) > 3 else '',
#                 q['correct_answer'],
#                 q['category']
#             ]
#             writer.writerow(row)
    
#     print(f"✓ {len(questions)} Fragen in {output_file_path} gespeichert")


# def main():
#     """
#     Hauptfunktion - anpassen je nach Dateipfad
#     """
#     import sys
    
#     # Ermögliche Command-Line Argument oder verwende Default
#     if len(sys.argv) > 1:
#         html_input = sys.argv[1]
#     else:
#         # Versuche verschiedene Default-Dateien
#         for candidate in ['Spezifische Fragen See.html']:
#             if Path(candidate).exists():
#                 html_input = candidate
#                 break
#         else:
#             html_input = 'questions.html'  # Fallback
    
#     # Output-Dateien (basierend auf Input-Dateiname)
#     base_name = Path(html_input).stem
#     json_output = f'{base_name}.json'
#     csv_output = f'{base_name}.csv'
    
#     try:
#         # Prüfe ob Eingabedatei existiert
#         if not Path(html_input).exists():
#             print(f"Fehler: Datei '{html_input}' nicht gefunden!")
#             print("Bitte den Dateipfad in der main() Funktion anpassen.")
#             return
        
#         # Parse HTML
#         print(f"Parsing {html_input}...")
#         questions = parse_html_questions(html_input)
        
#         if not questions:
#             print("Keine Fragen gefunden! HTML-Format überprüfen.")
#             return
        
#         # Speichere als JSON (Hauptformat)
#         save_as_json(questions, json_output)
        
#         # Speichere auch als CSV (alternative)
#         save_as_csv(questions, csv_output)
        
#         # Zusammenfassung
#         print("\n" + "="*50)
#         print(f"Verarbeitung abgeschlossen!")
#         print(f"Gesamt Fragen: {len(questions)}")
#         print(f"Output Formate: JSON und CSV")
#         print("="*50)
        
#         # Zeige erste Frage als Beispiel
#         if questions:
#             print("\nBeispiel - Erste Frage:")
#             q = questions[0]
#             print(f"Q{q['id']}: {q['question']}")
#             for ans in q['answers']:
#                 mark = "✓" if ans['letter'] == q['correct_answer'] else " "
#                 print(f"  [{mark}] {ans['letter']}) {ans['text'][:60]}...")
    
#     except Exception as e:
#         print(f"Fehler beim Parsing: {e}")
#         import traceback
#         traceback.print_exc()


# if __name__ == '__main__':
#     main()