"""Skill vocabulary + goal definitions used by ATS, matching and roadmap."""
import re

SKILLS = ["python", "java", "c++", "c", "javascript", "typescript", "react", "node.js", "express", "django",
    "flask", "fastapi", "spring boot", "html", "css", "tailwind", "sql", "mysql", "postgresql", "mongodb",
    "redis", "git", "github", "docker", "kubernetes", "aws", "azure", "gcp", "linux", "rest api", "graphql",
    "data structures", "algorithms", "oop", "dbms", "operating systems", "computer networks",
    "machine learning", "deep learning", "nlp", "pytorch", "tensorflow", "scikit-learn", "pandas", "numpy",
    "matplotlib", "power bi", "tableau", "excel", "statistics", "data analysis", "data visualization",
    "langchain", "langgraph", "rag", "llm", "opencv", "spark", "hadoop", "etl", "airflow", "ci/cd",
    "jenkins", "agile", "testing", "selenium", "junit", "pytest", "matlab", "autocad", "solidworks", "plc",
    "embedded systems", "vlsi", "arduino", "communication", "leadership"]

ALIASES = {"js": "javascript", "ml": "machine learning", "dl": "deep learning", "oops": "oop",
           "postgres": "postgresql", "sklearn": "scikit-learn", "nodejs": "node.js", "reactjs": "react",
           "k8s": "kubernetes", "dsa": "data structures", "os": "operating systems",
           "cn": "computer networks", "restful": "rest api", "rest apis": "rest api"}

GOAL_SKILLS = {
    "software_dev": ["data structures", "algorithms", "oop", "dbms", "git", "sql", "rest api"],
    "data_analyst": ["sql", "excel", "python", "pandas", "statistics", "data visualization", "power bi"],
    "ml_engineer": ["python", "machine learning", "deep learning", "pytorch", "numpy", "pandas", "scikit-learn"],
    "core": ["matlab", "autocad", "embedded systems", "plc", "communication"],
    "internship": ["git", "python", "html", "sql", "communication"],
    "higher_studies": ["algorithms", "statistics", "communication"],
    "custom": [],
}
GOAL_QUERIES = {"software_dev": "software engineer", "data_analyst": "data analyst",
                "ml_engineer": "machine learning engineer", "core": "graduate engineer trainee",
                "internship": "intern", "higher_studies": "research intern", "custom": ""}

# Learn-this-first ordering for the roadmap (earlier = more foundational)
ROADMAP_ORDER = ["git", "python", "c++", "java", "sql", "dbms", "data structures", "algorithms", "oop",
                 "operating systems", "computer networks", "html", "css", "javascript", "react", "rest api",
                 "docker", "statistics", "numpy", "pandas", "machine learning", "deep learning"]


def _pattern(s: str) -> re.Pattern:
    return re.compile(rf"(?<![\w+#.]){re.escape(s)}(?![\w+#])", re.I)


_PATTERNS = {s: _pattern(s) for s in SKILLS}
_ALIAS_PATTERNS = {a: (_pattern(a), t) for a, t in ALIASES.items()}


def find_skills(text: str) -> set[str]:
    """Return the set of known skills mentioned in text (case-insensitive, alias aware)."""
    found = {s for s, p in _PATTERNS.items() if p.search(text or "")}
    for _, (p, target) in _ALIAS_PATTERNS.items():
        if p.search(text or ""):
            found.add(target)
    return found
