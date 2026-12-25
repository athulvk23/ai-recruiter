"""Read a resume, work out what it says, and write interview questions about it.

Everything here is rule based, offline and repeatable: the same resume gives the same questions.
"""
import json
import re
from dataclasses import dataclass, field
from pathlib import Path

DATA = json.loads(Path(__file__).with_name("roles.json").read_text(encoding="utf-8"))
ROLES = DATA["roles"]
GENERAL = DATA["general"]
DEFAULT_ROLE = "Software Engineer"
CATEGORIES = ("role", "skill", "project", "achievement")

# Skill names that are also everyday words or single letters count only inside a skills section.
AMBIGUOUS = {"r", "go", "express", "sketch", "training", "security", "testing", "benefits", "budgeting",
             "communication", "monitoring", "modeling", "programming", "architecture", "excel", "infrastructure",
             "automation", "rag", "statistics", "react"}
ACRONYMS = {"aws", "gcp", "sql", "html", "css", "nlp", "llm", "rag", "r", "crm", "seo", "erp", "ci/cd", "hr policies"}
SPELLING = {"javascript": "JavaScript", "typescript": "TypeScript", "node.js": "Node.js", "next.js": "Next.js",
            "mongodb": "MongoDB", "postgresql": "PostgreSQL", "mysql": "MySQL", "pytorch": "PyTorch",
            "tensorflow": "TensorFlow", "rest api": "REST API", "power bi": "Power BI", "crm systems": "CRM systems",
            "hr policies": "HR policies", "jquery": "jQuery", "github": "GitHub", "numpy": "NumPy", "pytest": "pytest",
            "scikit-learn": "scikit-learn", "langchain": "LangChain", "jmeter": "JMeter", "adobe xd": "Adobe XD",
            "a/b testing": "A/B testing", "c++": "C++", "c#": "C#"}
PROPER = {"java", "python", "go", "rust", "git", "linux", "docker", "kubernetes", "terraform", "ansible", "jenkins",
          "azure", "prometheus", "grafana", "react", "angular", "vue", "redux", "tailwind", "django", "express",
          "flask", "figma", "sketch", "jira", "tableau", "excel", "selenium", "cypress", "postman", "jupyter", "pandas"}
VOCABULARY = sorted({s for role in ROLES.values() for s in role["skills"]}
                    | {"flask", "firebase", "supabase", "redis", "graphql", "kotlin", "swift", "php", "jquery",
                       "bootstrap", "github", "spring boot", "android", "flutter", "react native", "opencv"})

HEADINGS = {
    "experience": r"(?:work |professional |employment )?(?:experience|history)|internships?|employment",
    "skills": r"(?:technical |key |core |professional )?(?:skills?|competenc(?:y|ies)|technologies)(?: (?:&|and) \w+)?|tech stack",
    "projects": r"(?:academic |personal |key |major |selected )?projects?",
    "achievements": r"(?:key )?(?:achievements?|awards?|accomplishments?|honou?rs?)(?: (?:&|and) \w+)?|certifications?",
    "other": r"education|summary|(?:career )?objective|profile|about(?: me)?|interests|hobbies|languages|references"
             r"|contact|declaration|personal details|publications|activities|extracurricular activities",
}


@dataclass
class Resume:
    name: str
    text: str
    email: str = ""
    phone: str = ""
    years: float = 0
    skills: list = field(default_factory=list)
    sections: dict = field(default_factory=dict)


def display(skill):
    if skill in SPELLING:
        return SPELLING[skill]
    if skill in ACRONYMS:
        return skill.upper()
    return skill.capitalize() if skill in PROPER else skill


def read_resume(source, filename=None):
    """Return the text of a PDF, DOCX or TXT resume. `source` is a path or an open binary file.

    Raises ValueError, with a message fit to show, if the file cannot be used.
    """
    suffix = Path(filename or source).suffix.lower()
    try:
        if suffix == ".pdf":
            from pypdf import PdfReader
            text = "\n".join(page.extract_text() or "" for page in PdfReader(source).pages)
        elif suffix == ".docx":
            from docx import Document
            document = Document(str(source) if isinstance(source, Path) else source)
            cells = [cell.text for table in document.tables for row in table.rows for cell in row.cells]
            text = "\n".join([p.text for p in document.paragraphs] + cells)
        elif suffix == ".txt":
            data = source.read() if hasattr(source, "read") else Path(source).read_bytes()
            text = data.decode("utf-8-sig", errors="replace")
        else:
            raise ValueError("Unsupported file type. Use PDF, DOCX or TXT.")
    except (ValueError, FileNotFoundError):
        raise
    except Exception as error:
        raise ValueError("This file could not be read. It may be damaged or password protected.") from error
    text = text.replace("\x00", "").strip()
    if not text:
        raise ValueError("No text found. If this is a scan, export a text-based version first.")
    return text


def split_sections(text):
    sections = {key: [] for key in HEADINGS}
    current = "other"
    for line in text.splitlines():
        line = line.strip()
        if not line:
            continue
        before, colon, after = line.partition(":")
        label = re.sub(r"[^\w&\s]", " ", before).strip().lower()
        label = re.sub(r"\s+", " ", label)
        found = next((key for key, pattern in HEADINGS.items() if re.fullmatch(pattern, label)), None)
        if found:
            current = found
            if colon and after.strip():
                sections[current].append(after.strip())
        else:
            sections[current].append(line)
    return {key: "\n".join(lines) for key, lines in sections.items()}


def _mentions(term, text):
    return re.search(rf"(?<![\w+#.]){re.escape(term)}(?![\w+#]|\.\w)", text) is not None


def find_skills(text, skills_section=""):
    """Known skills mentioned in the text, those in the skills section first."""
    text, listed = text.lower(), skills_section.lower()
    first = [s for s in VOCABULARY if _mentions(s, listed)]
    rest = [s for s in VOCABULARY if s not in first and s not in AMBIGUOUS and _mentions(s, text)]
    first.sort(key=listed.find)
    return first + rest


def find_years(text):
    """The largest 'N years of experience' the resume states, or 0."""
    found = re.findall(r"(\d{1,2}(?:\.\d)?)\s*\+?\s*(?:years?|yrs?)\b(?=[^.\n]{0,40}\bexperience\b)", text, re.I)
    found += re.findall(r"\bexperience\b[^.\n]{0,20}?(\d{1,2}(?:\.\d)?)\s*\+?\s*(?:years?|yrs?)\b", text, re.I)
    return max((float(n) for n in found if float(n) <= 50), default=0)


def find_name(text, fallback):
    for line in text.splitlines()[:6]:
        line = re.split(r"\s[|•]\s|\s{3,}|,", line.strip())[0].strip()
        words = line.split()
        is_heading = any(re.fullmatch(p, line.lower()) for p in HEADINGS.values())
        if (2 <= len(words) <= 4 and not is_heading and not re.search(r"resume|curriculum", line, re.I)
                and line not in ROLES and all(re.fullmatch(r"[^\W\d_][\w.'’-]*", w) and w[0].isupper() for w in words)):
            return line.title() if line.isupper() else line
    return fallback


def parse_resume(text, fallback_name="Candidate"):
    email = re.search(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+", text)
    phone = re.search(r"(?<![\w.])\+?\d(?:[\s()-]{0,2}\d){9,13}(?!\w)", text)
    sections = split_sections(text)
    return Resume(
        name=find_name(text, fallback_name),
        text=text,
        email=email.group() if email else "",
        phone=phone.group().strip() if phone else "",
        years=find_years(text),
        skills=find_skills(text, sections["skills"]),
        sections=sections,
    )


def identify_role(resume):
    """The role whose skills and title fit the resume best."""
    text = resume.text.lower()
    def score(role):
        shared = len(set(ROLES[role]["skills"]) & set(resume.skills))
        return shared + 3 * _mentions(role.lower(), text)
    best = max(ROLES, key=score)
    return best if score(best) else DEFAULT_ROLE


def match_score(skills, required):
    """Percentage of the required skills the candidate has."""
    required = {s.strip().lower() for s in required if s.strip()}
    if not required:
        return 0
    return round(100 * len(required & {s.lower() for s in skills}) / len(required))


def _highlights(section, limit):
    """Short lines from a section that read like a title rather than a paragraph."""
    result = []
    for line in section.splitlines():
        if re.match(r"^[•●▪\-*–]", line):
            continue
        title = re.split(r"\s[|–—-]\s|:|\s\(", line)[0].strip(" .")
        words = title.split()
        if 1 <= len(words) <= 9 and title[:1].isupper() and not line.endswith(",") and re.search(r"[A-Za-z]{3}", title):
            if title not in result:
                result.append(title)
    return result[:limit]


def generate_questions(resume, role=None, focus_skills=(), per_category=5):
    """Return {category: [questions]} for the categories in CATEGORIES."""
    role = role if role in ROLES else identify_role(resume)
    wanted = [s.lower() for s in focus_skills] + ROLES[role]["skills"]
    # Skills the job needs first, then the rest of what the candidate lists.
    skills = sorted(resume.skills, key=lambda s: s not in wanted)

    skill_templates = [
        "What challenges have you faced when working with {}?",
        "Describe a project where you used {}. What was your part in it?",
        "How do you decide when {} is the right choice, and when it is not?",
        "How would you explain {} to a new team member?",
        "What mistake have you made with {}, and what did you learn?",
    ]
    skill_questions = [skill_templates[i % len(skill_templates)].format(display(s)) for i, s in enumerate(skills)]
    missing = [s for s in dict.fromkeys(s.lower() for s in focus_skills) if s not in resume.skills]
    gaps = [f"This role uses {display(s)}, which your resume does not mention. How would you get up to speed?" for s in missing[:2]]

    projects = _highlights(resume.sections.get("projects", ""), 3)
    project_templates = [
        'Walk me through "{}". What problem did it solve?',
        'What was the hardest technical decision in "{}"?',
        'If you rebuilt "{}" today, what would you change?',
    ]
    project_questions = [t.format(p) for t, p in zip(project_templates, projects)]
    achievements = _highlights(resume.sections.get("achievements", ""), 2)
    achievement_questions = [f'Tell me about "{a}". What did it take?' for a in achievements]

    keep = max(0, per_category - len(gaps))
    questions = {
        "role": ROLES[role]["questions"],
        "skill": skill_questions[:keep] + gaps + GENERAL["skills"],
        "project": project_questions + GENERAL["projects"],
        "achievement": achievement_questions + GENERAL["achievements"],
    }
    return {key: list(dict.fromkeys(values))[:per_category] for key, values in questions.items()}
