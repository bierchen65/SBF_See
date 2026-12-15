#!/usr/bin/env python3
"""
Flask Quiz-App für Prüfungsfragen mit Lernstands-Tracking und Wackelkandidaten-Fokus
"""

from flask import Flask, render_template, request, jsonify, session, redirect
import json
from pathlib import Path
import random
import uuid
import os
from datetime import datetime

app = Flask(__name__)
app.secret_key = 'quiz_app_secret_key_change_in_production'

# Lade die Fragen-Dateien
QUESTIONS_DIR = Path(__file__).parent
QUESTION_FILES = {
    'basisfragen': QUESTIONS_DIR / 'basisfragen.json',
    'speziell': QUESTIONS_DIR / 'Spezifische Fragen See.json',
}

# Unterkategorien (Feld "subcategory" in den Fragen-JSONs), in Anzeigereihenfolge
SUBCATEGORIES = {
    'recht': 'Recht & Definitionen',
    'zeichen': 'Schifffahrtszeichen & Schallsignale',
    'umwelt': 'Wetter - Natur - Umweltschutz',
    'motor': 'Seemannschaft & Motorkunde',
    'sicherheit': 'Sicherheit & Notfall',
    'regeln': 'Fahr- und Ausweichregeln',
    'lichter': 'Lichterführung & Signalkörper',
    'betonnung': 'Betonnung',
    'leuchtfeuer': 'Leuchtfeuer',
    'navigation': 'Navigation',
}

CATEGORY_NAMES = {
    'basisfragen': 'Basisfragen',
    'speziell': 'Spezifische Fragen See',
}

# Pfad für die persistente Statistik-Datenbank
STATS_FILE = QUESTIONS_DIR / 'user_stats.json'

def load_questions():
    """Lade alle Fragen aus den JSON-Dateien"""
    all_questions = {}
    
    for category, file_path in QUESTION_FILES.items():
        if file_path.exists():
            with open(file_path, 'r', encoding='utf-8') as f:
                questions = json.load(f)
                all_questions[category] = questions
                print(f"✓ {len(questions)} Fragen geladen aus {category}")
        else:
            print(f"⚠ Datei nicht gefunden: {file_path}")
    
    return all_questions

def load_user_stats():
    """Lädt die permanenten User-Statistiken aus der JSON-Datei"""
    if STATS_FILE.exists():
        try:
            with open(STATS_FILE, 'r', encoding='utf-8') as f:
                return json.load(f)
        except Exception:
            return {}
    return {}

def save_user_stats(stats):
    """Speichert die User-Statistiken in die JSON-Datei"""
    with open(STATS_FILE, 'w', encoding='utf-8') as f:
        json.dump(stats, f, ensure_ascii=False, indent=4)

def update_question_stat(question_id, is_correct):
    """Erhöht den Richtig-/Falsch-Zähler für eine spezifische Frage"""
    stats = load_user_stats()
    q_id = str(question_id)
    
    if q_id not in stats:
        stats[q_id] = {'correct': 0, 'wrong': 0}
        
    if is_correct:
        stats[q_id]['correct'] += 1
    else:
        stats[q_id]['wrong'] += 1
        
    save_user_stats(stats)

def clean_question_text(question_text):
    """Entfernt Bild-Captions aus der Frage
    
    Entfernt Text in eckigen Klammern, die Bild-Beschreibungen sind:
    [Hinweiszeichen E.17 - ...] wird entfernt
    """
    import re
    # Entfernt alles in eckigen Klammern
    cleaned = re.sub(r'\s*\[[^\]]+\]\s*', ' ', question_text)
    # Entfernt mehrfache Leerzeichen
    cleaned = re.sub(r'\s+', ' ', cleaned).strip()
    return cleaned

# Lade Fragen beim Start
QUESTIONS = load_questions()

# Globales Dictionary für blitzschnellen Zugriff auf Fragen via ID (als String-Key!)
QUESTIONS_BY_ID = {}
for cat_questions in QUESTIONS.values():
    for q in cat_questions:
        if 'id' in q:
            QUESTIONS_BY_ID[str(q['id'])] = q

# Fragen je Unterkategorie
QUESTIONS_BY_SUBCATEGORY = {key: [] for key in SUBCATEGORIES}
for cat_questions in QUESTIONS.values():
    for q in cat_questions:
        sub = q.get('subcategory')
        if sub in QUESTIONS_BY_SUBCATEGORY:
            QUESTIONS_BY_SUBCATEGORY[sub].append(q)

def get_struggling_ids():
    """Hilfsfunktion: Holt alle IDs der echten Wackelkandidaten als Strings"""
    user_stats = load_user_stats()
    struggling_ids = []
    for q_id, s in user_stats.items():
        correct = s.get('correct', 0)
        wrong = s.get('wrong', 0)
        if wrong > correct:
            struggling_ids.append(str(q_id))
    return struggling_ids

def shuffle_answers(question):
    """Mische die Antworten und merke die neue Position der richtigen Antwort."""
    question = question.copy()
    answers = [ans.copy() for ans in question['answers']] # Deep Copy der Dictionaries
    
    original_correct = question.get('correct_answer') or question.get('correct') or 'a'
    
    correct_index = ord(str(original_correct).lower()) - ord('a')
    if correct_index >= len(answers) or correct_index < 0:
        correct_index = 0
        
    correct_answer_text = answers[correct_index]['text']
    
    random.shuffle(answers)
    
    new_correct_letter = 'a'
    for idx, ans in enumerate(answers):
        if ans['text'] == correct_answer_text:
            new_correct_letter = chr(ord('a') + idx)
            break
    
    for idx, ans in enumerate(answers):
        ans['letter'] = chr(ord('a') + idx)
    
    question['answers'] = answers
    question['correct_answer'] = new_correct_letter
    
    # Behalte die images bei, wenn vorhanden
    if 'images' not in question:
        question['images'] = []
    
    return question

@app.route('/')
def index():
    """Startseite mit Quiz-Optionen"""
    categories = list(QUESTIONS.keys())
    total_questions = sum(len(q) for q in QUESTIONS.values())
    
    return render_template('index.html', 
                         categories=categories,
                         total_questions=total_questions)

@app.route('/api/start-quiz', methods=['POST'])
def start_quiz():
    """Starte ein neues Quiz - Garantiert gefiltert nach Wackelkandidaten"""
    data = request.json or {}
    category = data.get('category')
    
    if category == 'struggling':
        # Holen AUSSCHLIESSLICH die IDs der Wackelkandidaten
        s_ids = get_struggling_ids()
        chosen_questions = []
        for qid in s_ids:
            # Hier sichern wir ab, dass sowohl String- als auch Int-IDs gefunden werden
            if str(qid) in QUESTIONS_BY_ID:
                chosen_questions.append(QUESTIONS_BY_ID[str(qid)])
        display_category_name = 'Wackelkandidaten'
        
        # Sicherheitsanker: Wenn die Liste leer ist, brechen wir ab und laden NICHT alle Fragen!
        if not chosen_questions:
            return jsonify({'error': 'Keine Wackelkandidaten zum Lernen vorhanden!'}), 400
            
    elif category and category in QUESTIONS:
        chosen_questions = QUESTIONS[category].copy()
        display_category_name = CATEGORY_NAMES.get(category, category)
    elif category and category in SUBCATEGORIES:
        chosen_questions = QUESTIONS_BY_SUBCATEGORY[category].copy()
        display_category_name = SUBCATEGORIES[category]
    else:
        chosen_questions = []
        for cat_questions in QUESTIONS.values():
            chosen_questions.extend(cat_questions)
        display_category_name = 'alle'
            
    if not chosen_questions:
        return jsonify({'error': 'Keine Fragen gefunden!'}), 400
        
    question_ids = [str(q['id']) for q in chosen_questions]
    random.shuffle(question_ids)
    
    session['quiz_id'] = str(uuid.uuid4())
    session['questions'] = question_ids  
    session['current_index'] = 0
    session['score'] = 0
    session['answers'] = []
    session['category'] = display_category_name
    
    first_id = question_ids[0]
    orig_q = QUESTIONS_BY_ID[first_id]
    shuffled_q = shuffle_answers(orig_q)
    
    session['current_shuffled_question'] = {
        'id': first_id,
        'answers': shuffled_q['answers'],
        'correct_answer': shuffled_q['correct_answer']
    }
    
    first_question_safe = {
        'id': shuffled_q.get('id'),
        'question': clean_question_text(shuffled_q['question']),
        'answers': shuffled_q['answers'],
        'images': shuffled_q.get('images', []),
        'total': len(question_ids),
        'current': 1
    }
    
    return jsonify(first_question_safe)

@app.route('/api/answer', methods=['POST'])
def submit_answer():
    """Verarbeite eine Antwort, tracke Statistik und gebe die nächste Frage zurück"""
    data = request.json or {}
    user_answer = data.get('answer', '').lower()
    
    if 'questions' not in session or 'current_shuffled_question' not in session:
        return jsonify({'error': 'Quiz-Sitzung nicht gefunden'}), 400
        
    question_ids = session['questions']
    current_index = session.get('current_index', 0)
    
    if current_index >= len(question_ids):
        return jsonify({'error': 'Quiz beendet'}), 400
        
    current_shuffled = session['current_shuffled_question']
    q_id = current_shuffled['id']
    orig_q = QUESTIONS_BY_ID[q_id]
    
    is_correct = user_answer == current_shuffled['correct_answer']
    
    update_question_stat(q_id, is_correct)
    
    answers = session.get('answers', [])
    answers.append({
        'question_id': q_id,
        'question': clean_question_text(orig_q['question']),
        'images': orig_q.get('images', []),
        'user_answer': user_answer,
        'correct_answer': current_shuffled['correct_answer'],
        'is_correct': is_correct
    })
    session['answers'] = answers
    
    if is_correct:
        session['score'] = session.get('score', 0) + 1
        
    next_index = current_index + 1
    session['current_index'] = next_index
    
    response = {
        'is_correct': is_correct,
        'correct_answer': current_shuffled['correct_answer'],
        'correct_answer_text': next(
            (a['text'] for a in current_shuffled['answers'] 
             if a['letter'] == current_shuffled['correct_answer']),
            ''
        )
    }
    
    if next_index < len(question_ids):
        next_id = question_ids[next_index]
        next_orig_q = QUESTIONS_BY_ID[next_id]
        next_shuffled_q = shuffle_answers(next_orig_q)
        
        session['current_shuffled_question'] = {
            'id': next_id,
            'answers': next_shuffled_q['answers'],
            'correct_answer': next_shuffled_q['correct_answer']
        }
        
        response['next_question'] = {
            'id': next_shuffled_q['id'],
            'question': clean_question_text(next_shuffled_q['question']),
            'answers': next_shuffled_q['answers'],
            'images': next_shuffled_q.get('images', []),
            'total': len(question_ids),
            'current': next_index + 1
        }
    else:
        response['quiz_finished'] = True
        response['score'] = session['score']
        response['total'] = len(question_ids)
        response['percentage'] = round((session['score'] / len(question_ids)) * 100, 1)
        
    return jsonify(response)

@app.route('/results')
def results():
    """Zeige die Quiz-Ergebnisse"""
    if 'answers' not in session:
        return redirect('/')
        
    answers = session.get('answers', [])
    score = session.get('score', 0)
    category = session.get('category', 'alle')
    
    return render_template('results.html',
                         answers=answers,
                         score=score,
                         total=len(answers),
                         category=category,
                         percentage=round((score / len(answers)) * 100, 1) if answers else 0)

@app.route('/quiz')
def quiz():
    # Das Quiz wird von quiz.html selbst über /api/start-quiz gestartet,
    # daher ist hier keine bestehende Sitzung nötig.
    return render_template('quiz.html')

@app.route('/questions')
def questions_overview():
    """Zeige alle Fragen mit Antworten und korrekter Markierung"""
    return render_template('questions.html')

@app.route('/debug')
def debug():
    """Debug-Seite für Fragen und Bilder"""
    return render_template('debug.html')

@app.route('/stats')
def stats_page():
    return render_template('stats.html')

@app.route('/api/all-questions')
def get_all_questions():
    """Gebe alle Fragen mit Antworten und korrekter Markierung zurück"""
    result = []
    
    for category, cat_questions in QUESTIONS.items():
        for q in cat_questions:
            original_correct = q.get('correct_answer') or q.get('correct') or 'a'
            correct_idx = ord(str(original_correct).lower()) - ord('a')

            question_data = {
                'id': q['id'],
                'category': category,
                'subcategory': q.get('subcategory'),
                'question': clean_question_text(q['question']),
                'images': q.get('images', []),
                'answers': q['answers'],
                'correct_answer': original_correct,
                'correct_idx': correct_idx
            }
            result.append(question_data)
    
    return jsonify(result)

@app.route('/api/struggling-questions')
def get_struggling_questions():
    s_ids = get_struggling_ids()
    result = []
    
    for qid in s_ids:
        if str(qid) in QUESTIONS_BY_ID:
            q = QUESTIONS_BY_ID[str(qid)]
            original_correct = q.get('correct_answer') or q.get('correct') or 'a'
            correct_idx = ord(str(original_correct).lower()) - ord('a')
            correct_text = q['answers'][correct_idx]['text'] if correct_idx < len(q['answers']) else ''
            
            result.append({
                'id': q['id'],
                'question': clean_question_text(q['question']),
                'answers': q['answers'],
                'correct_answer': original_correct,
                'correct_text': correct_text
            })
    return jsonify(result)

@app.route('/api/stats')
def get_stats():
    user_stats = load_user_stats()
    
    def calc_category_stats(questions_list):
        total = len(questions_list)
        unseen = 0
        mastered = 0  
        struggling = 0  
        
        for q in questions_list:
            q_id = str(q['id'])
            if q_id not in user_stats:
                unseen += 1
            else:
                correct = user_stats[q_id].get('correct', 0)
                wrong = user_stats[q_id].get('wrong', 0)
                if correct == 0 and wrong == 0:
                    unseen += 1
                elif correct >= 2 and correct > wrong:
                    mastered += 1
                elif wrong > correct:
                    struggling += 1
        
        learning = total - unseen - mastered - struggling
        return {
            'total': total,
            'unseen': unseen,
            'mastered': mastered,
            'struggling': struggling,
            'learning': learning
        }

    # Reihenfolge der Schlüssel = Anzeigereihenfolge im Frontend.
    # 'group' sagt dem Frontend, in welchem Abschnitt die Karte erscheint.
    stats_data = {}

    all_questions = [q for cat_q in QUESTIONS.values() for q in cat_q]
    stats_data['all'] = {
        'name': 'Alle Fragen',
        'group': 'all',
        'metrics': calc_category_stats(all_questions)
    }

    for category, cat_q in QUESTIONS.items():
        stats_data[category] = {
            'name': CATEGORY_NAMES.get(category, category.capitalize()),
            'group': 'main',
            'metrics': calc_category_stats(cat_q)
        }

    for sub_key, sub_name in SUBCATEGORIES.items():
        stats_data[sub_key] = {
            'name': sub_name,
            'group': 'sub',
            'metrics': calc_category_stats(QUESTIONS_BY_SUBCATEGORY[sub_key])
        }

    # Flask sortiert JSON-Schlüssel standardmäßig alphabetisch; die Reihenfolge
    # wird deshalb zusätzlich als Liste mitgeschickt.
    return jsonify({'order': list(stats_data.keys()), 'categories': stats_data})

# ---------------------------------------------------------------------------
# Prüfungsmodus: 15 feste Fragebögen (7 Basisfragen + 23 spezifische Fragen See)
# ---------------------------------------------------------------------------
EXAM_FILE = QUESTIONS_DIR / 'pruefungsboegen.json'
EXAM_RESULTS_FILE = QUESTIONS_DIR / 'exam_results.json'

with open(EXAM_FILE, 'r', encoding='utf-8') as f:
    EXAM_CONFIG = json.load(f)
EXAM_SHEETS = EXAM_CONFIG['boegen']


def is_basis_question(question_id):
    return int(question_id) <= 72


def load_exam_results():
    if EXAM_RESULTS_FILE.exists():
        try:
            with open(EXAM_RESULTS_FILE, 'r', encoding='utf-8') as f:
                return json.load(f)
        except Exception:
            return []
    return []


def save_exam_result(result):
    results = load_exam_results()
    results.append(result)
    with open(EXAM_RESULTS_FILE, 'w', encoding='utf-8') as f:
        json.dump(results, f, ensure_ascii=False, indent=2)


@app.route('/pruefung')
def exam_page():
    return render_template('exam.html')


@app.route('/api/exam/sheets')
def exam_sheets():
    """Übersicht der 15 Bögen mit letztem und bestem Ergebnis"""
    results = load_exam_results()
    sheets = []
    for number in range(1, len(EXAM_SHEETS) + 1):
        attempts = [r for r in results if r['sheet'] == number]
        sheets.append({
            'number': number,
            'attempts': len(attempts),
            'passed_count': sum(1 for r in attempts if r['passed']),
            'last': attempts[-1] if attempts else None,
        })
    return jsonify({
        'sheets': sheets,
        'duration_minutes': EXAM_CONFIG['dauer_minuten'],
        'pass_basis': EXAM_CONFIG['bestehen']['basis'],
        'pass_see': EXAM_CONFIG['bestehen']['see'],
    })


@app.route('/api/exam/start', methods=['POST'])
def exam_start():
    """Startet einen Fragebogen. Reihenfolge der Fragen ist fest, die Antworten werden gemischt."""
    data = request.json or {}
    try:
        sheet = int(data.get('sheet'))
    except (TypeError, ValueError):
        sheet = random.randint(1, len(EXAM_SHEETS))
    if not 1 <= sheet <= len(EXAM_SHEETS):
        return jsonify({'error': 'Diesen Fragebogen gibt es nicht.'}), 400

    questions = []
    correct = {}
    for qid in EXAM_SHEETS[sheet - 1]:
        shuffled = shuffle_answers(QUESTIONS_BY_ID[str(qid)])
        correct[str(qid)] = shuffled['correct_answer']
        questions.append({
            'id': qid,
            'part': 'basis' if is_basis_question(qid) else 'see',
            'question': clean_question_text(shuffled['question']),
            'images': shuffled.get('images', []),
            # ohne highlighted_keywords, damit die Lösung nicht durchscheint
            'answers': [{'letter': a['letter'], 'text': a['text']} for a in shuffled['answers']],
        })

    session['exam'] = {'sheet': sheet, 'correct': correct}
    return jsonify({
        'sheet': sheet,
        'questions': questions,
        'duration_minutes': EXAM_CONFIG['dauer_minuten'],
    })


@app.route('/api/exam/submit', methods=['POST'])
def exam_submit():
    """Wertet den Fragebogen aus, aktualisiert die Lernstatistik und speichert das Ergebnis"""
    exam = session.get('exam')
    if not exam:
        return jsonify({'error': 'Keine laufende Prüfung gefunden.'}), 400

    data = request.json or {}
    given = {str(k): str(v).lower() for k, v in (data.get('answers') or {}).items()}

    details = []
    basis_correct = see_correct = basis_total = see_total = 0
    for qid in EXAM_SHEETS[exam['sheet'] - 1]:
        qid = str(qid)
        orig = QUESTIONS_BY_ID[qid]
        correct_idx = ord(str(orig.get('correct_answer') or 'a').lower()) - ord('a')
        correct_orig = orig['answers'][correct_idx]
        user_answer = given.get(qid)
        is_correct = user_answer == exam['correct'][qid]

        if is_basis_question(qid):
            basis_total += 1
            basis_correct += is_correct
        else:
            see_total += 1
            see_correct += is_correct

        # Nur beantwortete Fragen fließen in die Lernstatistik ein
        if user_answer:
            update_question_stat(qid, is_correct)

        details.append({
            'id': int(qid),
            'part': 'basis' if is_basis_question(qid) else 'see',
            'user_answer': user_answer,
            'correct_answer': exam['correct'][qid],
            'is_correct': is_correct,
            'correct_text': correct_orig['text'],
            'highlighted_keywords': correct_orig.get('highlighted_keywords', []),
        })

    passed = (basis_correct >= EXAM_CONFIG['bestehen']['basis']
              and see_correct >= EXAM_CONFIG['bestehen']['see'])
    result = {
        'sheet': exam['sheet'],
        'date': datetime.now().isoformat(timespec='seconds'),
        'basis_correct': basis_correct,
        'basis_total': basis_total,
        'see_correct': see_correct,
        'see_total': see_total,
        'passed': passed,
        'duration_seconds': data.get('duration_seconds'),
    }
    save_exam_result(result)
    session.pop('exam', None)

    return jsonify({**result, 'details': details,
                    'pass_basis': EXAM_CONFIG['bestehen']['basis'],
                    'pass_see': EXAM_CONFIG['bestehen']['see']})


@app.route('/api/exam/reset', methods=['POST'])
def exam_reset():
    """Löscht die Ergebnisse der Prüfungsbögen (alle oder nur einen Bogen).
    Der Lernstand pro Frage (user_stats.json) bleibt dabei erhalten."""
    data = request.json or {}
    sheet = data.get('sheet')
    try:
        if sheet is None:
            remaining = []
        else:
            remaining = [r for r in load_exam_results() if r['sheet'] != int(sheet)]
        with open(EXAM_RESULTS_FILE, 'w', encoding='utf-8') as f:
            json.dump(remaining, f, ensure_ascii=False, indent=2)
        return jsonify({'success': True})
    except Exception as e:
        return jsonify({'error': f'Fehler beim Zurücksetzen: {str(e)}'}), 500


@app.route('/api/export')
def export_progress():
    """Lernstand als JSON (zum Übertragen zwischen PC und iPhone-App)"""
    return jsonify({
        'format': 'sbf-see-lernstand',
        'version': 1,
        'exported_at': datetime.now().isoformat(timespec='seconds'),
        'user_stats': load_user_stats(),
        'exam_results': load_exam_results(),
    })


@app.route('/api/import', methods=['POST'])
def import_progress():
    """Ersetzt den Lernstand durch einen exportierten Stand"""
    data = request.json or {}
    if data.get('format') != 'sbf-see-lernstand':
        return jsonify({'error': 'Das ist keine gültige Lernstand-Datei.'}), 400
    user_stats = data.get('user_stats') or {}
    exam_results = data.get('exam_results') or []
    if not isinstance(user_stats, dict) or not isinstance(exam_results, list):
        return jsonify({'error': 'Die Lernstand-Datei ist beschädigt.'}), 400
    save_user_stats(user_stats)
    with open(EXAM_RESULTS_FILE, 'w', encoding='utf-8') as f:
        json.dump(exam_results, f, ensure_ascii=False, indent=2)
    return jsonify({'success': True, 'questions': len(user_stats), 'exams': len(exam_results)})


@app.route('/api/reset-stats', methods=['POST'])
def reset_stats():
    """Setzt alle Statistiken zurück, indem die user_stats.json geleert wird"""
    try:
        # Leere das Statistik-File
        save_user_stats({})
        
        # Optional: Lösche auch die aktuelle Quiz-Session, falls aktiv
        session.pop('questions', None)
        session.pop('answers', None)
        session.pop('current_index', None)
        
        return jsonify({'success': True, 'message': 'Statistiken erfolgreich zurückgesetzt.'})
    except Exception as e:
        return jsonify({'error': f'Fehler beim Zurücksetzen: {str(e)}'}), 500
    
if __name__ == "__main__":
    port = int(os.environ.get("PORT", 5000))
    app.run(host="0.0.0.0", port=port)