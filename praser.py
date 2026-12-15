"""
Script zum Parsen von Prüfungsfragen aus HTML und speichern als JSON/CSV
Die richtige Antwort ist immer a)

Inklusive Unterstützung für eingebettete Bilder/Symbole (ohne Duplikate).
Zusätzlich: Integration von key_finder.py
- Keywords in der richtigen Antwort markieren
- highlighted_keywords ins JSON schreiben
"""

import json
import re
from pathlib import Path
from bs4 import BeautifulSoup
from copy import deepcopy


# ----------------------------
# key_finder (integriert)
# ----------------------------
def tokenize(text: str):
    return re.findall(r"\w+", text.lower(), re.UNICODE)


def add_highlighted_keywords(questions):
    """
    Ergänzt pro Frage:
    - correct_answer["text"] enthält <mark>...</mark> um Keywords der richtigen Antwort
    - correct_answer["highlighted_keywords"] = Liste der Keywords
    """
    result = deepcopy(questions)

    for question in result:
        correct_letter = question.get("correct_answer", "a")

        # richtige Answer-Entry finden
        correct_answer = next(
            (a for a in question["answers"] if a.get("letter") == correct_letter),
            None
        )
        if not correct_answer:
            continue

        correct_words = tokenize(correct_answer.get("text", ""))

        wrong_words = set()
        for answer in question["answers"]:
            if answer.get("letter") != correct_letter:
                wrong_words.update(tokenize(answer.get("text", "")))

        keywords = {
            w for w in correct_words
            if w not in wrong_words and len(w) > 2
        }

        # Im Originaltext markieren
        text = correct_answer["text"]
        for word in sorted(keywords, key=len, reverse=True):
            pattern = re.compile(rf"\b({re.escape(word)})\b", re.IGNORECASE)
            # text = pattern.sub(r"<mark>\1</mark>", text)

        correct_answer["text"] = text
        correct_answer["highlighted_keywords"] = sorted(keywords)

    return result


# ----------------------------
# HTML Parsing
# ----------------------------
def parse_html_questions(html_file_path):
    """
    Parst HTML-Datei und extrahiert Fragen mit Antworten sowie Bildern.

    Args:
        html_file_path: Pfad zur HTML-Datei

    Returns:
        Liste mit Fragen-Diktionären
    """
    with open(html_file_path, 'r', encoding='utf-8') as f:
        html_content = f.read()

    soup = BeautifulSoup(html_content, 'html.parser')
    questions = []

    paragraphs = soup.find_all('p')

    for para in paragraphs:
        text = para.get_text(strip=True)

        match = re.match(r'^(\d+)\.\s+(.+)$', text) or re.match(r'^(\d+)\.(.+)$', text)
        if not match and re.match(r'^(\d+)\.', text):
            match = re.match(r'^(\d+)\.(.*)$', text)

        if match:
            question_num = int(match.group(1))
            question_text = match.group(2).strip()

            ol = para.find_next('ol')

            if ol:
                # --- BILDER-SUCHE ---
                images = []
                seen_urls = set()

                for img in para.find_all('img'):
                    img_src = img.get('src', '')
                    if img_src and img_src not in seen_urls:
                        seen_urls.add(img_src)
                        images.append({
                            'url': img_src,
                            'title': img.get('title', img.get('alt', 'Bild'))
                        })

                for sibling in para.find_next_siblings():
                    if sibling == ol:
                        break

                    if hasattr(sibling, 'find_all'):
                        for img in sibling.find_all('img'):
                            img_src = img.get('src', '')
                            if img_src and img_src not in seen_urls:
                                seen_urls.add(img_src)
                                images.append({
                                    'url': img_src,
                                    'title': img.get('title', img.get('alt', 'Bild'))
                                })

                # --- ANTWORTEN PARSEN ---
                answers = []
                list_items = ol.find_all('li')

                for idx, li in enumerate(list_items):
                    answer_text = li.get_text(strip=True)
                    answer_text = answer_text.replace('\n', ' ').strip()
                    answers.append({
                        'letter': chr(97 + idx),
                        'text': answer_text
                    })

                question_dict = {
                    'id': question_num,
                    'question': question_text.strip(),
                    'images': images,
                    'answers': answers,
                    'correct_answer': 'a',
                    'category': 'Basisfragen'
                }

                if not any(q['id'] == question_num for q in questions):
                    questions.append(question_dict)

    return questions


# ----------------------------
# Speichern
# ----------------------------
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


# ----------------------------
# Main
# ----------------------------
def html_args():
    """Kommandozeilen-Argumente ohne Optionen wie --force"""
    import sys
    return [a for a in sys.argv[1:] if not a.startswith('--')]


def force_overwrite():
    """True, wenn das Skript mit --force gestartet wurde"""
    import sys
    return '--force' in sys.argv[1:]


def run_parser(html_input: str):
    base_name = Path(html_input).stem
    json_output = f'{base_name}.json'
    csv_output = f'{base_name}.csv'

    # Überschreibschutz: Die JSON-Dateien enthalten von Hand gepflegte Daten
    # (highlighted_keywords, subcategory). Ohne --force wird deshalb nie eine
    # vorhandene JSON überschrieben, sondern in <name>.neu.json geschrieben.
    if Path(json_output).exists():
        if force_overwrite():
            backup = f'{json_output}.bak'
            Path(backup).write_bytes(Path(json_output).read_bytes())
            print(f"⚠ --force: '{json_output}' wird überschrieben, Sicherung in '{backup}'")
        else:
            json_output = f'{base_name}.neu.json'
            csv_output = f'{base_name}.neu.csv'
            print(f"🛡 '{base_name}.json' existiert bereits und wird NICHT überschrieben.")
            print(f"   Ausgabe geht nach '{json_output}'. Zum Überschreiben: python praser.py --force")

    try:
        if not Path(html_input).exists():
            print(f"Fehler: Datei '{html_input}' nicht gefunden!")
            return

        print(f"Parsing {html_input}...")
        questions = parse_html_questions(html_input)

        if not questions:
            print("Keine Fragen gefunden! HTML-Format überprüfen.")
            return

        # Integrierter key_finder Schritt:
        # Keywords markieren in der richtigen Antwort und in JSON speichern
        questions_with_keys = add_highlighted_keywords(questions)

        save_as_json(questions_with_keys, json_output)
        save_as_csv(questions_with_keys, csv_output)

        print("\n" + "=" * 50)
        print(f"Verarbeitung abgeschlossen! Gesamt Fragen: {len(questions_with_keys)}")
        print("=" * 50)

    except Exception as e:
        print(f"Fehler beim Parsing: {e}")
        import traceback
        traceback.print_exc()


def main1():
    if html_args():
        html_input = html_args()[0]
    else:
        for candidate in ['basisfragen.html']:
            if Path(candidate).exists():
                html_input = candidate
                break
        else:
            html_input = 'questions.html'

    run_parser(html_input)


def main2():
    if html_args():
        html_input = html_args()[0]
    else:
        for candidate in ['Spezifische Fragen See.html']:
            if Path(candidate).exists():
                html_input = candidate
                break
        else:
            html_input = 'questions.html'

    run_parser(html_input)


if __name__ == '__main__':
    main1()
    main2()




# """
# Script zum Parsen von Prüfungsfragen aus HTML und speichern als JSON
# Die richtige Antwort ist immer a)
# Inklusive Unterstützung für eingebettete Bilder/Symbole (ohne Duplikate).
# """

# import json
# import re
# from pathlib import Path
# from bs4 import BeautifulSoup


# def parse_html_questions(html_file_path):
#     """
#     Parst HTML-Datei und extrahiert Fragen mit Antworten sowie Bildern.
    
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
    
#     # Alle Paragraphen finden
#     paragraphs = soup.find_all('p')
    
#     for para in paragraphs:
#         text = para.get_text(strip=True)
        
#         # Nach Fragen-Muster suchen (z.B. "4. Wie lang ist...")
#         match = re.match(r'^(\d+)\.\s+(.+)$', text) or re.match(r'^(\d+)\.(.+)$', text)
        
#         if not match and re.match(r'^(\d+)\.', text):
#             match = re.match(r'^(\d+)\.(.*)$', text)
            
#         if match:
#             question_num = int(match.group(1))
#             question_text = match.group(2).strip()
            
#             # Die nächste ol (ordered list) mit Antworten finden
#             ol = para.find_next('ol')
            
#             if ol:
#                 # --- BILDER-SUCHE ---
#                 images = []
#                 seen_urls = set()  # Verhindert Duplikate
                
#                 # 1. Bilder direkt im Fragen-Paragraph suchen
#                 for img in para.find_all('img'):
#                     img_src = img.get('src', '')
#                     if img_src and img_src not in seen_urls:
#                         seen_urls.add(img_src)
#                         images.append({
#                             'url': img_src,
#                             'title': img.get('title', img.get('alt', 'Bild'))
#                         })
                
#                 # 2. Bilder in den Elementen zwischen Paragraph und Antwortliste suchen
#                 for sibling in para.find_next_siblings():
#                     if sibling == ol:
#                         break  # Stop, wenn wir bei den Antworten angekommen sind
                    
#                     if hasattr(sibling, 'find_all'):
#                         for img in sibling.find_all('img'):
#                             img_src = img.get('src', '')
#                             if img_src and img_src not in seen_urls:
#                                 seen_urls.add(img_src)
#                                 images.append({
#                                     'url': img_src,
#                                     'title': img.get('title', img.get('alt', 'Bild'))
#                                 })
                
#                 # --- ANTWORTEN PARSEN ---
#                 answers = []
#                 list_items = ol.find_all('li')
                
#                 for idx, li in enumerate(list_items):
#                     answer_text = li.get_text(strip=True)
#                     answer_text = answer_text.replace('\n', ' ').strip()
#                     answers.append({
#                         'letter': chr(97 + idx),  # a, b, c, d
#                         'text': answer_text
#                     })
                
#                 # Frage zum Dictionary hinzufügen
#                 question_dict = {
#                     'id': question_num,
#                     'question': question_text.strip(),
#                     'images': images,
#                     'answers': answers,
#                     'correct_answer': 'a',
#                     'category': 'Basisfragen'
#                 }
                
#                 # Duplikate durch eventuell doppelt gematchte <p> Tags verhindern
#                 if not any(q['id'] == question_num for q in questions):
#                     questions.append(question_dict)
    
#     return questions


# def save_as_json(questions, output_file_path):
#     with open(output_file_path, 'w', encoding='utf-8') as f:
#         json.dump(questions, f, ensure_ascii=False, indent=2)
#     print(f"✓ {len(questions)} Fragen in {output_file_path} gespeichert")


# def save_as_csv(questions, output_file_path):
#     import csv
#     with open(output_file_path, 'w', newline='', encoding='utf-8') as f:
#         writer = csv.writer(f, delimiter='|')
#         writer.writerow(['ID', 'Frage', 'Bilder-URLs', 'Antwort A', 'Antwort B', 'Antwort C', 'Antwort D', 'Richtig', 'Kategorie'])
        
#         for q in questions:
#             img_urls = ",".join([img['url'] for img in q['images']])
#             row = [
#                 q['id'],
#                 q['question'],
#                 img_urls,
#                 q['answers'][0]['text'] if len(q['answers']) > 0 else '',
#                 q['answers'][1]['text'] if len(q['answers']) > 1 else '',
#                 q['answers'][2]['text'] if len(q['answers']) > 2 else '',
#                 q['answers'][3]['text'] if len(q['answers']) > 3 else '',
#                 q['correct_answer'],
#                 q['category']
#             ]
#             writer.writerow(row)
    
#     print(f"✓ {len(questions)} Fragen in {output_file_path} gespeichert")


# def main1():
#     import sys
#     if len(sys.argv) > 1:
#         html_input = sys.argv[1]
#     else:
#         for candidate in ['basisfragen.html']:
#             if Path(candidate).exists():
#                 html_input = candidate
#                 break
#         else:
#             html_input = 'questions.html'
    
#     base_name = Path(html_input).stem
#     json_output = f'{base_name}.json'
#     csv_output = f'{base_name}.csv'
    
#     try:
#         if not Path(html_input).exists():
#             print(f"Fehler: Datei '{html_input}' nicht gefunden!")
#             return
        
#         print(f"Parsing {html_input}...")
#         questions = parse_html_questions(html_input)
        
#         if not questions:
#             print("Keine Fragen gefunden! HTML-Format überprüfen.")
#             return
        
#         save_as_json(questions, json_output)
#         save_as_csv(questions, csv_output)
        
#         print("\n" + "="*50)
#         print(f"Verarbeitung abgeschlossen! Gesamt Fragen: {len(questions)}")
#         print("="*50)
        
#     except Exception as e:
#         print(f"Fehler beim Parsing: {e}")
#         import traceback
#         traceback.print_exc()

# def main2():
#     import sys
#     if len(sys.argv) > 1:
#         html_input = sys.argv[1]
#     else:
#         for candidate in ['Spezifische Fragen See.html']:
#             if Path(candidate).exists():
#                 html_input = candidate
#                 break
#         else:
#             html_input = 'questions.html'
    
#     base_name = Path(html_input).stem
#     json_output = f'{base_name}.json'
#     csv_output = f'{base_name}.csv'
    
#     try:
#         if not Path(html_input).exists():
#             print(f"Fehler: Datei '{html_input}' nicht gefunden!")
#             return
        
#         print(f"Parsing {html_input}...")
#         questions = parse_html_questions(html_input)
        
#         if not questions:
#             print("Keine Fragen gefunden! HTML-Format überprüfen.")
#             return
        
#         save_as_json(questions, json_output)
#         save_as_csv(questions, csv_output)
        
#         print("\n" + "="*50)
#         print(f"Verarbeitung abgeschlossen! Gesamt Fragen: {len(questions)}")
#         print("="*50)
        
#     except Exception as e:
#         print(f"Fehler beim Parsing: {e}")
#         import traceback
#         traceback.print_exc()

# if __name__ == '__main__':
#     main1()
#     main2()