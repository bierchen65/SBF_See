/*
 * Offline-Version der Flask-API (app.py) für die PWA.
 *
 * Die Seiten der Flask-App rufen fetch('/api/...') auf. Dieses Skript fängt
 * genau diese Aufrufe ab und beantwortet sie lokal im Browser:
 *   - Fragen und Prüfungsbögen kommen aus data/*.json (vom Service Worker offline gespeichert)
 *   - Lernstand und Prüfungsergebnisse liegen im localStorage des Geräts
 *   - Die laufende Quiz-/Prüfungssitzung liegt im sessionStorage (wie die Flask-Session)
 *
 * Wichtig: Die Logik muss zu app.py passen. Wer dort etwas ändert, ändert es hier auch.
 */
(function () {
    'use strict';

    const STATS_KEY = 'sbf_user_stats';
    const EXAM_KEY = 'sbf_exam_results';
    const SESSION_KEY = 'sbf_session';

    const KEY_STORE = 'sbf_key';
    const ENC_FILE = 'data/app.enc.json';
    const IS_LOGIN_PAGE = /login\.html$/.test(location.pathname);

    const realFetch = window.fetch.bind(window);

    // ------------------------------------------------------------ Anmeldung
    /*
     * Fragen, Prüfungsbögen und Bilder liegen nur verschlüsselt in data/app.enc.json.
     * Beim Anmelden wird aus dem Passwort per PBKDF2 der Schlüssel abgeleitet. Gespeichert
     * wird nur dieser Schlüssel (nicht das Passwort), damit die App offline ohne
     * erneute Eingabe startet.
     */
    const b64ToBytes = s => Uint8Array.from(atob(s), c => c.charCodeAt(0));
    const bytesToB64 = b => btoa(String.fromCharCode(...new Uint8Array(b)));

    let encPromise = null;
    const loadEncrypted = () => encPromise || (encPromise = realFetch(ENC_FILE).then(r => {
        if (!r.ok) throw new Error('Daten nicht gefunden (' + r.status + ')');
        return r.json();
    }));

    async function deriveKey(password, enc) {
        const base = await crypto.subtle.importKey('raw', new TextEncoder().encode(password), 'PBKDF2', false, ['deriveBits']);
        const bits = await crypto.subtle.deriveBits(
            {name: 'PBKDF2', hash: 'SHA-256', salt: b64ToBytes(enc.salt), iterations: enc.iterations},
            base, 256);
        return new Uint8Array(bits);
    }

    async function decrypt(rawKey, enc) {
        const key = await crypto.subtle.importKey('raw', rawKey, 'AES-GCM', false, ['decrypt']);
        const plain = await crypto.subtle.decrypt({name: 'AES-GCM', iv: b64ToBytes(enc.iv)}, key, b64ToBytes(enc.data));
        return JSON.parse(new TextDecoder().decode(plain));
    }

    function goToLogin(reason) {
        const next = location.pathname.split('/').pop() + location.search;
        location.replace('login.html?next=' + encodeURIComponent(next) + (reason ? '&grund=' + reason : ''));
    }

    window.sbfAuth = {
        isLoggedIn: () => !!localStorage.getItem(KEY_STORE),
        /* true bei richtigem Passwort; der Schlüssel wird dann gespeichert */
        async login(password) {
            const enc = await loadEncrypted();
            const rawKey = await deriveKey(password, enc);
            try {
                await decrypt(rawKey, enc);
            } catch (e) {
                return false;
            }
            localStorage.setItem(KEY_STORE, bytesToB64(rawKey));
            return true;
        },
        logout() {
            localStorage.removeItem(KEY_STORE);
            sessionStorage.clear();
            location.replace('login.html');
        },
    };

    if (!IS_LOGIN_PAGE && !window.sbfAuth.isLoggedIn()) {
        goToLogin();
    }

    // ---------------------------------------------------------------- Daten
    let dataPromise = null;
    function loadData() {
        if (!dataPromise) {
            dataPromise = loadEncrypted().then(async enc => {
                try {
                    return await decrypt(b64ToBytes(localStorage.getItem(KEY_STORE) || ''), enc);
                } catch (e) {
                    // Passwort wurde beim Neubau geändert oder Schlüssel fehlt
                    localStorage.removeItem(KEY_STORE);
                    goToLogin('neu');
                    throw e;
                }
            }).then(({questions: q, exam}) => {
                const byId = {};
                const bySub = {};
                Object.keys(q.subcategories).forEach(k => bySub[k] = []);
                Object.values(q.categories).forEach(list => list.forEach(question => {
                    byId[String(question.id)] = question;
                    if (bySub[question.subcategory]) bySub[question.subcategory].push(question);
                }));
                return {
                    questions: q.categories,             // {basisfragen: [...], speziell: [...]}
                    categoryNames: q.category_names,
                    subcategories: q.subcategories,      // {key: name} in Anzeigereihenfolge
                    byId, bySub,
                    exam,
                };
            });
        }
        return dataPromise;
    }

    // ------------------------------------------------------------- Speicher
    function readJSON(storage, key, fallback) {
        try {
            const raw = storage.getItem(key);
            return raw ? JSON.parse(raw) : fallback;
        } catch (e) {
            return fallback;
        }
    }
    const loadUserStats = () => readJSON(localStorage, STATS_KEY, {});
    const saveUserStats = s => localStorage.setItem(STATS_KEY, JSON.stringify(s));
    const loadExamResults = () => readJSON(localStorage, EXAM_KEY, []);
    const saveExamResults = r => localStorage.setItem(EXAM_KEY, JSON.stringify(r));
    const getSession = () => readJSON(sessionStorage, SESSION_KEY, {});
    const setSession = s => sessionStorage.setItem(SESSION_KEY, JSON.stringify(s));

    function updateQuestionStat(questionId, isCorrect) {
        const stats = loadUserStats();
        const id = String(questionId);
        if (!stats[id]) stats[id] = {correct: 0, wrong: 0};
        stats[id][isCorrect ? 'correct' : 'wrong'] += 1;
        saveUserStats(stats);
    }

    function getStrugglingIds() {
        const stats = loadUserStats();
        return Object.keys(stats).filter(id => (stats[id].wrong || 0) > (stats[id].correct || 0));
    }

    // ---------------------------------------------------------------- Helfer
    function shuffle(array) {
        const a = [...array];
        for (let i = a.length - 1; i > 0; i--) {
            const j = Math.floor(Math.random() * (i + 1));
            [a[i], a[j]] = [a[j], a[i]];
        }
        return a;
    }

    function correctIndex(question) {
        const letter = String(question.correct_answer || question.correct || 'a').toLowerCase();
        const idx = letter.charCodeAt(0) - 97;
        return idx >= 0 && idx < question.answers.length ? idx : 0;
    }

    /* Antworten mischen, neue Position der richtigen Antwort merken (wie shuffle_answers) */
    function shuffleAnswers(question) {
        const correctText = question.answers[correctIndex(question)].text;
        const answers = shuffle(question.answers.map(a => ({...a})));
        let newCorrect = 'a';
        answers.forEach((a, i) => {
            a.letter = String.fromCharCode(97 + i);
            if (a.text === correctText) newCorrect = a.letter;
        });
        return {...question, answers, correct_answer: newCorrect, images: question.images || []};
    }

    function publicQuestion(q, total, current) {
        return {
            id: q.id,
            question: q.question,
            answers: q.answers,
            images: q.images || [],
            total, current,
        };
    }

    function calcCategoryStats(list, userStats) {
        let unseen = 0, mastered = 0, struggling = 0;
        list.forEach(q => {
            const s = userStats[String(q.id)];
            if (!s || ((s.correct || 0) === 0 && (s.wrong || 0) === 0)) unseen++;
            else if (s.correct >= 2 && s.correct > s.wrong) mastered++;
            else if (s.wrong > s.correct) struggling++;
        });
        const total = list.length;
        return {total, unseen, mastered, struggling, learning: total - unseen - mastered - struggling};
    }

    const isBasis = id => Number(id) <= 72;

    // --------------------------------------------------------------- Routen
    const routes = {
        'GET /api/stats': async (d) => {
            const userStats = loadUserStats();
            const all = Object.values(d.questions).flat();
            const categories = {all: {name: 'Alle Fragen', group: 'all', metrics: calcCategoryStats(all, userStats)}};
            Object.entries(d.questions).forEach(([key, list]) => {
                categories[key] = {name: d.categoryNames[key] || key, group: 'main', metrics: calcCategoryStats(list, userStats)};
            });
            Object.entries(d.subcategories).forEach(([key, name]) => {
                categories[key] = {name, group: 'sub', metrics: calcCategoryStats(d.bySub[key], userStats)};
            });
            return [200, {order: Object.keys(categories), categories}];
        },

        'POST /api/start-quiz': async (d, body) => {
            const category = body.category;
            let chosen, name;
            if (category === 'struggling') {
                chosen = getStrugglingIds().map(id => d.byId[id]).filter(Boolean);
                name = 'Wackelkandidaten';
                if (!chosen.length) return [400, {error: 'Keine Wackelkandidaten zum Lernen vorhanden!'}];
            } else if (category && d.questions[category]) {
                chosen = d.questions[category];
                name = d.categoryNames[category] || category;
            } else if (category && d.subcategories[category]) {
                chosen = d.bySub[category];
                name = d.subcategories[category];
            } else {
                chosen = Object.values(d.questions).flat();
                name = 'alle';
            }
            if (!chosen.length) return [400, {error: 'Keine Fragen gefunden!'}];

            const ids = shuffle(chosen.map(q => String(q.id)));
            const first = shuffleAnswers(d.byId[ids[0]]);
            setSession({
                ...getSession(),
                questions: ids, current_index: 0, score: 0, answers: [], category: name,
                current: {id: ids[0], answers: first.answers, correct_answer: first.correct_answer},
            });
            return [200, publicQuestion(first, ids.length, 1)];
        },

        'POST /api/answer': async (d, body) => {
            const s = getSession();
            if (!s.questions || !s.current) return [400, {error: 'Quiz-Sitzung nicht gefunden'}];
            if (s.current_index >= s.questions.length) return [400, {error: 'Quiz beendet'}];

            const userAnswer = String(body.answer || '').toLowerCase();
            const cur = s.current;
            const orig = d.byId[cur.id];
            const isCorrect = userAnswer === cur.correct_answer;
            updateQuestionStat(cur.id, isCorrect);

            s.answers.push({
                question_id: cur.id, question: orig.question, images: orig.images || [],
                user_answer: userAnswer, correct_answer: cur.correct_answer, is_correct: isCorrect,
            });
            if (isCorrect) s.score += 1;
            s.current_index += 1;

            const response = {
                is_correct: isCorrect,
                correct_answer: cur.correct_answer,
                correct_answer_text: (cur.answers.find(a => a.letter === cur.correct_answer) || {}).text || '',
            };
            if (s.current_index < s.questions.length) {
                const next = shuffleAnswers(d.byId[s.questions[s.current_index]]);
                s.current = {id: String(next.id), answers: next.answers, correct_answer: next.correct_answer};
                response.next_question = publicQuestion(next, s.questions.length, s.current_index + 1);
            } else {
                response.quiz_finished = true;
                response.score = s.score;
                response.total = s.questions.length;
                response.percentage = Math.round((s.score / s.questions.length) * 1000) / 10;
            }
            setSession(s);
            return [200, response];
        },

        /* Nur PWA: ersetzt die serverseitig gerenderte Ergebnisseite */
        'GET /api/results': async () => {
            const s = getSession();
            if (!s.answers) return [400, {error: 'Kein Quiz gefunden'}];
            const total = s.answers.length;
            return [200, {
                answers: s.answers, score: s.score, total, category: s.category || 'alle',
                percentage: total ? Math.round((s.score / total) * 1000) / 10 : 0,
            }];
        },

        'GET /api/all-questions': async (d) => {
            const result = [];
            Object.entries(d.questions).forEach(([category, list]) => list.forEach(q => {
                result.push({
                    id: q.id, category, subcategory: q.subcategory, question: q.question,
                    images: q.images || [], answers: q.answers,
                    correct_answer: q.correct_answer || 'a', correct_idx: correctIndex(q),
                });
            }));
            return [200, result];
        },

        'GET /api/struggling-questions': async (d) => {
            return [200, getStrugglingIds().map(id => d.byId[id]).filter(Boolean).map(q => ({
                id: q.id, question: q.question, answers: q.answers, images: q.images || [],
                correct_answer: q.correct_answer || 'a',
                correct_text: q.answers[correctIndex(q)].text,
            }))];
        },

        'POST /api/reset-stats': async () => {
            saveUserStats({});
            const s = getSession();
            delete s.questions; delete s.answers; delete s.current_index;
            setSession(s);
            return [200, {success: true, message: 'Statistiken erfolgreich zurückgesetzt.'}];
        },

        // ------------------------------------------------------ Prüfungsmodus
        'GET /api/exam/sheets': async (d) => {
            const results = loadExamResults();
            const sheets = d.exam.boegen.map((_, i) => {
                const attempts = results.filter(r => r.sheet === i + 1);
                return {
                    number: i + 1,
                    attempts: attempts.length,
                    passed_count: attempts.filter(r => r.passed).length,
                    last: attempts.length ? attempts[attempts.length - 1] : null,
                };
            });
            return [200, {
                sheets,
                duration_minutes: d.exam.dauer_minuten,
                pass_basis: d.exam.bestehen.basis,
                pass_see: d.exam.bestehen.see,
            }];
        },

        'POST /api/exam/start': async (d, body) => {
            let sheet = parseInt(body.sheet, 10);
            if (isNaN(sheet)) sheet = Math.floor(Math.random() * d.exam.boegen.length) + 1;
            if (sheet < 1 || sheet > d.exam.boegen.length) return [400, {error: 'Diesen Fragebogen gibt es nicht.'}];

            const correct = {};
            const questions = d.exam.boegen[sheet - 1].map(qid => {
                const q = shuffleAnswers(d.byId[String(qid)]);
                correct[String(qid)] = q.correct_answer;
                return {
                    id: qid,
                    part: isBasis(qid) ? 'basis' : 'see',
                    question: q.question,
                    images: q.images || [],
                    answers: q.answers.map(a => ({letter: a.letter, text: a.text})),
                };
            });
            setSession({...getSession(), exam: {sheet, correct}});
            return [200, {sheet, questions, duration_minutes: d.exam.dauer_minuten}];
        },

        'POST /api/exam/submit': async (d, body) => {
            const s = getSession();
            const exam = s.exam;
            if (!exam) return [400, {error: 'Keine laufende Prüfung gefunden.'}];

            const given = {};
            Object.entries(body.answers || {}).forEach(([k, v]) => given[String(k)] = String(v).toLowerCase());

            let basisCorrect = 0, seeCorrect = 0, basisTotal = 0, seeTotal = 0;
            const details = d.exam.boegen[exam.sheet - 1].map(qidNum => {
                const qid = String(qidNum);
                const orig = d.byId[qid];
                const correctOrig = orig.answers[correctIndex(orig)];
                const userAnswer = given[qid];
                const isCorrect = userAnswer === exam.correct[qid];
                if (isBasis(qid)) { basisTotal++; basisCorrect += isCorrect; }
                else { seeTotal++; seeCorrect += isCorrect; }
                if (userAnswer) updateQuestionStat(qid, isCorrect);
                return {
                    id: Number(qid),
                    part: isBasis(qid) ? 'basis' : 'see',
                    user_answer: userAnswer || null,
                    correct_answer: exam.correct[qid],
                    is_correct: isCorrect,
                    correct_text: correctOrig.text,
                    highlighted_keywords: correctOrig.highlighted_keywords || [],
                };
            });

            const passed = basisCorrect >= d.exam.bestehen.basis && seeCorrect >= d.exam.bestehen.see;
            const result = {
                sheet: exam.sheet,
                date: new Date().toISOString().slice(0, 19),
                basis_correct: basisCorrect, basis_total: basisTotal,
                see_correct: seeCorrect, see_total: seeTotal,
                passed,
                duration_seconds: body.duration_seconds ?? null,
            };
            const results = loadExamResults();
            results.push(result);
            saveExamResults(results);
            delete s.exam;
            setSession(s);

            return [200, {...result, details, pass_basis: d.exam.bestehen.basis, pass_see: d.exam.bestehen.see}];
        },

        'POST /api/exam/reset': async (d, body) => {
            const sheet = body.sheet;
            saveExamResults(sheet == null ? [] : loadExamResults().filter(r => r.sheet !== Number(sheet)));
            return [200, {success: true}];
        },

        // ----------------------------------------------- Lernstand übertragen
        'GET /api/export': async () => [200, {
            format: 'sbf-see-lernstand',
            version: 1,
            exported_at: new Date().toISOString().slice(0, 19),
            user_stats: loadUserStats(),
            exam_results: loadExamResults(),
        }],

        'POST /api/import': async (d, body) => {
            if (body.format !== 'sbf-see-lernstand') return [400, {error: 'Das ist keine gültige Lernstand-Datei.'}];
            const userStats = body.user_stats || {};
            const examResults = body.exam_results || [];
            if (typeof userStats !== 'object' || Array.isArray(userStats) || !Array.isArray(examResults)) {
                return [400, {error: 'Die Lernstand-Datei ist beschädigt.'}];
            }
            saveUserStats(userStats);
            saveExamResults(examResults);
            return [200, {success: true, questions: Object.keys(userStats).length, exams: examResults.length}];
        },
    };

    // ------------------------------------------------- fetch() abfangen
    window.fetch = async function (input, init = {}) {
        const url = typeof input === 'string' ? input : input.url;
        const path = url.replace(location.origin, '');
        if (!path.startsWith('/api/')) return realFetch(input, init);

        const method = (init.method || 'GET').toUpperCase();
        const handler = routes[`${method} ${path.split('?')[0]}`];
        if (!handler) {
            return new Response(JSON.stringify({error: 'Unbekannter API-Aufruf: ' + path}), {status: 404});
        }
        let body = {};
        try { body = init.body ? JSON.parse(init.body) : {}; } catch (e) { body = {}; }

        const data = await loadData();
        const [status, payload] = await handler(data, body || {});
        return new Response(JSON.stringify(payload), {
            status,
            headers: {'Content-Type': 'application/json'},
        });
    };

    // Daten schon beim Laden der Seite anfordern
    if (!IS_LOGIN_PAGE && window.sbfAuth.isLoggedIn()) {
        loadData().catch(() => {});
    }

    // "Abmelden" auf der Startseite einblenden
    if (/(\/|index\.html)$/.test(location.pathname)) {
        document.addEventListener('DOMContentLoaded', () => {
            const link = document.createElement('a');
            link.href = '#';
            link.textContent = '🔒 Abmelden';
            link.style.cssText = 'display:block;text-align:center;margin:30px auto 20px;color:rgba(255,255,255,.85);font-weight:bold;text-decoration:none;';
            link.onclick = e => {
                e.preventDefault();
                if (confirm('Abmelden? Dein Lernstand bleibt auf diesem Gerät gespeichert.')) window.sbfAuth.logout();
            };
            document.body.appendChild(link);
        });
    }

    // ------------------------------------------------- Service Worker
    if ('serviceWorker' in navigator) {
        window.addEventListener('load', () => {
            navigator.serviceWorker.register('sw.js').catch(err => console.warn('Service Worker:', err));
        });
    }

    // Lernstand möglichst dauerhaft speichern (Safari löscht sonst ggf. nach längerer Nichtnutzung)
    if (navigator.storage && navigator.storage.persist) {
        navigator.storage.persist().catch(() => {});
    }
})();
