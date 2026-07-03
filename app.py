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

app = Flask(__name__)
app.secret_key = 'quiz_app_secret_key_change_in_production'

# Lade die Fragen-Dateien
QUESTIONS_DIR = Path(__file__).parent
QUESTION_FILES = {
    'basisfragen': QUESTIONS_DIR / 'basisfragen.json',
    'speziell': QUESTIONS_DIR / 'Spezifische Fragen See.json',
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
        display_category_name = category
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
    if 'questions' not in session:
        return redirect('/')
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
                'question': clean_question_text(q['question']),
                'images': q.get('images', []),
                'answers': q['answers'],
                'correct_answer': original_correct,
                'correct_idx': correct_idx
            }
            result.append(question_data)
    
    return jsonify(result)
    
    return jsonify(result)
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

    categories = list(QUESTIONS.keys())
    stats_data = {}
    
    all_questions = []
    for category in categories:
        cat_q = QUESTIONS[category]
        all_questions.extend(cat_q)
        stats_data[category] = {
            'name': 'Spezifische Fragen See' if category == 'speziell' else category.capitalize(),
            'metrics': calc_category_stats(cat_q)
        }
        
    stats_data['all'] = {
        'name': 'Alle Fragen',
        'metrics': calc_category_stats(all_questions)
    }
    
    return jsonify(stats_data)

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