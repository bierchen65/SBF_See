#!/usr/bin/env python3
"""
Flask Quiz-App für Prüfungsfragen
"""

from flask import Flask, render_template, request, jsonify, session
import json
from pathlib import Path
import random
from functools import wraps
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

# Lade Fragen beim Start
QUESTIONS = load_questions()

def shuffle_answers(question):
    """
    Mische die Antworten und merke die neue Position der richtigen Antwort.
    Die richtige Antwort ist immer 'a' in der original Datei.
    """
    question = question.copy()
    answers = question['answers'].copy()
    original_correct = question['correct_answer']
    
    # Finde den Index der richtigen Antwort (a = index 0)
    correct_index = ord(original_correct) - ord('a')
    correct_answer_text = answers[correct_index]['text']
    
    # Mische die Antworten
    random.shuffle(answers)
    
    # Finde die neue Position der richtigen Antwort
    new_correct_letter = None
    for idx, ans in enumerate(answers):
        if ans['text'] == correct_answer_text:
            new_correct_letter = chr(ord('a') + idx)
            break
    
    # Aktualisiere die Antwort-Buchstaben
    for idx, ans in enumerate(answers):
        ans['letter'] = chr(ord('a') + idx)
    
    question['answers'] = answers
    question['correct_answer'] = new_correct_letter
    
    return question

def get_shuffled_questions(category=None, shuffle_answers_flag=True):
    """
    Hole Fragen aus einer Kategorie oder alle Fragen,
    mische ihre Reihenfolge und optional ihre Antworten.
    """
    if category and category in QUESTIONS:
        questions = QUESTIONS[category].copy()
    else:
        # Alle Fragen kombinieren
        questions = []
        for cat_questions in QUESTIONS.values():
            questions.extend(cat_questions)
    
    # Mische die Reihenfolge der Fragen
    random.shuffle(questions)
    
    # Mische die Antworten innerhalb jeder Frage
    if shuffle_answers_flag:
        questions = [shuffle_answers(q) for q in questions]
    
    return questions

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
    """Starte ein neues Quiz"""
    data = request.json
    category = data.get('category')  # None = alle Fragen
    
    # Lade und mische Fragen
    questions = get_shuffled_questions(category=category, shuffle_answers_flag=True)
    
    if not questions:
        return jsonify({'error': 'Keine Fragen gefunden'}), 400
    
    # Speichere die Quiz-Sitzung
    quiz_id = str(uuid.uuid4())
    session['quiz_id'] = quiz_id
    session['questions'] = questions
    session['current_index'] = 0
    session['score'] = 0
    session['answers'] = []
    session['category'] = category or 'alle'
    
    # Gebe die erste Frage zurück
    first_question = questions[0].copy()
    # Entferne die richtige Antwort vom Response (für Sicherheit)
    first_question_safe = {
        'id': first_question.get('id'),
        'question': first_question['question'],
        'answers': first_question['answers'],
        'total': len(questions),
        'current': 1
    }
    
    return jsonify(first_question_safe)

@app.route('/api/answer', methods=['POST'])
def submit_answer():
    """Verarbeite eine Antwort und gebe die nächste Frage zurück"""
    data = request.json
    user_answer = data.get('answer', '').lower()
    
    # Prüfe ob eine Quiz-Sitzung existiert
    if 'questions' not in session:
        return jsonify({'error': 'Quiz-Sitzung nicht gefunden'}), 400
    
    questions = session['questions']
    current_index = session.get('current_index', 0)
    
    if current_index >= len(questions):
        return jsonify({'error': 'Quiz beendet'}), 400
    
    current_question = questions[current_index]
    is_correct = user_answer == current_question['correct_answer']
    
    # Speichere die Antwort
    answers = session.get('answers', [])
    answers.append({
        'question_id': current_question['id'],
        'question': current_question['question'],
        'user_answer': user_answer,
        'correct_answer': current_question['correct_answer'],
        'is_correct': is_correct
    })
    session['answers'] = answers
    
    # Aktualisiere den Score
    if is_correct:
        session['score'] = session.get('score', 0) + 1
    
    # Gehe zur nächsten Frage
    session['current_index'] = current_index + 1
    
    response = {
        'is_correct': is_correct,
        'correct_answer': current_question['correct_answer'],
        'correct_answer_text': next(
            (a['text'] for a in current_question['answers'] 
             if a['letter'] == current_question['correct_answer']),
            ''
        )
    }
    
    # Prüfe ob mehr Fragen vorhanden sind
    if session['current_index'] < len(questions):
        next_question = questions[session['current_index']].copy()
        next_question_safe = {
            'id': next_question.get('id'),
            'question': next_question['question'],
            'answers': next_question['answers'],
            'total': len(questions),
            'current': session['current_index'] + 1
        }
        response['next_question'] = next_question_safe
    else:
        response['quiz_finished'] = True
        response['score'] = session['score']
        response['total'] = len(questions)
        response['percentage'] = round((session['score'] / len(questions)) * 100, 1)
    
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
    """Quiz-Seite"""
    if 'questions' not in session:
        # Starte mit allen Fragen als Default
        questions = get_shuffled_questions(category=None)
        session['questions'] = questions
        session['current_index'] = 0
        session['score'] = 0
        session['answers'] = []
    
    return render_template('quiz.html')

@app.route('/api/stats')
def get_stats():
    """Gebe Statistiken zurück"""
    categories = list(QUESTIONS.keys())
    stats = {}
    
    for category in categories:
        stats[category] = {
            'name': category.replace('speziell', 'Spezifische Fragen See'),
            'count': len(QUESTIONS[category])
        }
    
    stats['all'] = {
        'name': 'Alle Fragen',
        'count': sum(len(q) for q in QUESTIONS.values())
    }
    
    return jsonify(stats)

# if __name__ == '__main__':
#     print("\n" + "="*50)
#     print("🚀 Quiz-App startet...")
#     print("="*50)
#     print("Besuche: http://localhost:5000")
#     print("="*50 + "\n")
    
if __name__ == "__main__":
    port = int(os.environ.get("PORT", 5000))
    app.run(host="0.0.0.0", port=port)
