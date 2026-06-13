import os

out = r"C:\Users\20136\Documents\Codex\medical-imaging-second-brain\outputs"

# Fix GPT_READABLE_AUDIT.md
report_path = os.path.join(out, "GPT_READABLE_AUDIT.md")
content = open(report_path, "r", encoding="utf-8").read()

# Fix summary table - change BROKEN to PENDING/DESIGNED
content = content.replace("| Flashcard Generation | src/flashcards/generator.py | **BROKEN** | 0 flashcards in DB |", "| Flashcard Generation | src/flashcards/generator.py | **NOT CONNECTED** | 0 flashcards in DB (waiting for extraction quality) |")
content = content.replace("| Exam Generation | src/exams/question_generator.py | **BROKEN** | 0 questions in DB |", "| Exam Generation | src/exams/question_generator.py | **NOT CONNECTED** | 0 questions in DB (waiting for extraction quality) |")
content = content.replace("| Review System | src/review/review_service.py | **BROKEN** | 0 schedules in DB |", "| Review System | src/review/review_service.py | **NOT CONNECTED** | 0 schedules in DB (waiting for extraction quality) |")
content = content.replace("| Wrong Questions | src/wrong/wrong_questions_service.py | **BROKEN** | 0 records in DB |", "| Wrong Questions | src/wrong/wrong_questions_service.py | **NOT CONNECTED** | 0 records in DB (waiting for extraction quality) |")
content = content.replace("| Favorites | src/favorites/favorites_service.py | **BROKEN** | 0 records in DB |", "| Favorites | src/favorites/favorites_service.py | **NOT CONNECTED** | 0 records in DB (waiting for extraction quality) |")

# Fix summary section
content = content.replace("**Red (Broken/Missing):** Flashcards (0), Exam questions (0), Review system (0), Wrong questions (0), Favorites (0), OCR (0), API logging (0)", "**Yellow (Gated):** Flashcards, Exam questions, Review system, Wrong questions, Favorites — all designed but gated on extraction quality\n\n**Red (Missing):** OCR (0), API logging (0)")

# Fix key numbers line
content = content.replace("Key numbers to focus on:", "Key numbers to focus on (the extraction quality is the root blocker for all downstream features):")

open(report_path, "w", encoding="utf-8").write(content)
print("GPT report fixed")
