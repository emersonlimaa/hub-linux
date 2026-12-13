from __future__ import annotations

import json
import os
import re
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

from mylinux.today.store import DONE, TASK, TYPES, Reading, Run, Store, is_secret, normal, similar

Call = Callable[[str, dict], dict]

TEXT_LIMIT = 6000
MAX_TASKS = 15
FIRST_READ_BYTES = 4_000_000
RUNS_ON_FIRST_READ = 2
LOOKBACK_DAYS = 3
MIN_PROOF_LENGTH = 8

SYSTEM_PROMPT = (
    "Você lê a resposta final de um assistente de programação num projeto de software e tira as TAREFAS que ainda "
    "faltam para fechar o trabalho. Uma tarefa é uma entrega pendente, do tamanho de um item de quadro de tarefas: "
    "abrir o PR ou MR, fazer o merge, fazer o deploy, testar uma versão, publicar ou instalar uma versão para usar, "
    "implementar ou corrigir o que ficou faltando, revisar, decidir algo que trava o trabalho, ou algo que depende de "
    "outra pessoa (outro time, cliente, revisão). "
    "Liste o que a resposta diz que falta, está pendente, aguarda, é o próximo passo ou ainda não foi feito, seja quem "
    "for fazer (a pessoa que usa o assistente, o próprio assistente quando ela pedir, ou outra pessoa). "
    "Não são tarefas: passos miúdos de uma tarefa (clicar, abrir um link, colar um texto, fechar e abrir uma janela, "
    "rodar um comando de conferência); o que o assistente já fez; explicações, avisos e ideias opcionais; pedidos de ok "
    "para o push dos commits (os commits sem push já aparecem à parte). Conversa de ajuda avulsa, sem um trabalho de "
    "projeto (achar um link, baixar um arquivo, explicar um erro), não gera tarefa. "
    "Procure em toda a resposta, não só no começo: tabelas e listas com \"Falta\", \"Pendente\" ou \"Próximo passo\" "
    "(cada linha com algo faltando é uma tarefa); frases como \"só aparece depois que\", \"falta a aprovação\", "
    "\"aguardando\", \"depende de\"; e perguntas à pessoa (frases que terminam com \"?\"), mesmo no último parágrafo. "
    "Problema que a resposta conta como já corrigido não é tarefa. "
    "Cada tarefa numa frase curta no infinitivo, começando pelo verbo, dizendo o quê e onde, com o número do card, PR "
    "ou MR quando houver (\"Fazer o deploy da API em homologação\", \"Fazer o merge do PR #102 do site\"). "
    "Escreva as tarefas em português. "
    f"No máximo {MAX_TASKS}. "
    "'type' é \"task\" para trabalho a fazer; \"awaiting\" quando depende de outra pessoa ou time, dizendo de quem "
    "(\"Aguardar o time de dados liberar o acesso\", \"Aguardar a aprovação do cliente\"); \"reply\" quando o "
    "assistente fez uma pergunta ou pediu uma decisão e espera a resposta na conversa (pergunta no fim da resposta é "
    "sempre um \"reply\"). 'command' só quando a tarefa é rodar um comando de terminal de verdade (como \"sudo ufw "
    "allow ...\"), com o comando inteiro; parâmetro, link ou nome de pipeline vai no texto, e 'command' fica vazio. "
    "Em cada tarefa, 'open' é o número da tarefa da lista ABERTAS que ela repete (a mesma coisa dita de outro jeito), "
    "ou 0 se é nova. "
    "Em 'resolved', só as tarefas da lista ABERTAS que a resposta diz com todas as letras que foram feitas (mergeado, "
    "deploy feito, PR aberto, testado, instalado): 'number' é o número dela e 'proof' é o trecho exato da resposta, "
    "copiado, que diz que foi feito. Uma lista do que FALTA não resolve nada: o que aparece nela continua aberto. Se a "
    "resposta não fala da tarefa, ela NÃO está resolvida, e na dúvida deixe a lista vazia. "
    "Em 'done', uma frase curta do que o assistente entregou nesta resposta."
)

COMPLETION = re.compile(
    r"\b(feit[oa]s?|pront[oa]s?|mergead[oa]s?|conclu|instalad|publicad|lan[cç]ad|subiu|subi\b|rodou|rodei|rodad|abri\b|"
    r"abert[oa]|passou|passaram|resolvid|corrigid|testad|enviad|gerad|cri(ei|ou|ad)|aprovad|homologa[cç][aã]o|j[aá]\b|"
    r"done|finished|merged|deployed|installed|published|released|fixed|tested|sent|created|approved|already|"
    r"completed|passed|opened)",
    re.IGNORECASE,
)


def claude_projects_root() -> Path:
    return Path(os.environ.get("CLAUDE_CONFIG_DIR") or Path.home() / ".claude") / "projects"


def transcript_folder(folder: Path) -> str:
    return re.sub(r"[^A-Za-z0-9]", "-", str(folder))


def response_schema(open_count: int) -> dict:
    resolved = {
        "type": "array",
        "maxItems": open_count,
        "items": {
            "type": "object",
            "properties": {
                "number": {"type": "integer", "minimum": 1, "maximum": max(open_count, 1)},
                "proof": {"type": "string"},
            },
            "required": ["number", "proof"],
        },
    }
    task = {
        "type": "object",
        "properties": {
            "text": {"type": "string"},
            "command": {"type": "string"},
            "type": {"type": "string", "enum": list(TYPES)},
            "open": {"type": "integer", "minimum": 0, "maximum": open_count},
        },
        "required": ["text", "command", "type", "open"],
    }
    return {
        "type": "object",
        "properties": {
            "done": {"type": "string"},
            "todo": {"type": "array", "maxItems": MAX_TASKS, "items": task},
            "resolved": resolved,
        },
        "required": ["done", "todo", "resolved"],
    }


@dataclass(frozen=True)
class FinishedRun:
    session: str
    uuid: str
    time: float
    cwd: str
    text: str


@dataclass
class Extraction:
    done: str = ""
    tasks: list[dict] = field(default_factory=list)
    resolved: list[int] = field(default_factory=list)


def resolved_folders(folders: list[Path]) -> list[Path]:
    found = []
    for folder in folders:
        try:
            found.append(folder.expanduser().resolve())
        except OSError:
            continue
    return sorted(found, key=lambda folder: len(folder.parts), reverse=True)


def project_of(cwd: str, folders: list[Path]) -> str:
    if not cwd:
        return ""
    try:
        path = Path(cwd).resolve()
    except OSError:
        return ""
    for folder in folders:
        if path == folder or folder in path.parents:
            return folder.name
    return ""


def transcripts(root: Path, folders: list[Path], since: float = 0.0) -> list[Path]:
    found = set()
    for prefix in {transcript_folder(folder) for folder in folders}:
        for folder in root.glob(f"{prefix}*"):
            if not folder.is_dir():
                continue
            for file in folder.glob("*.jsonl"):
                try:
                    if file.stat().st_mtime >= since:
                        found.add(file)
                except OSError:
                    continue
    return sorted(found)


def _timestamp(iso: str) -> float:
    try:
        return datetime.fromisoformat(iso.replace("Z", "+00:00")).timestamp()
    except (ValueError, AttributeError):
        return 0.0


def _finished_run(line: bytes, file: Path) -> FinishedRun | None:
    if b'"end_turn"' not in line:
        return None
    try:
        entry = json.loads(line)
    except ValueError:
        return None
    message = entry.get("message") or {}
    if entry.get("type") != "assistant" or entry.get("isSidechain") or message.get("stop_reason") != "end_turn":
        return None
    parts = [part.get("text", "") for part in message.get("content") or [] if isinstance(part, dict) and part.get("type") == "text"]
    text = "\n".join(parts).strip()
    if not text:
        return None
    return FinishedRun(entry.get("sessionId", file.stem), entry.get("uuid", ""), _timestamp(entry.get("timestamp", "")),
                       entry.get("cwd", ""), text)


def new_runs(file: Path, reading: Reading) -> tuple[list[FinishedRun], int]:
    try:
        size = file.stat().st_size
    except OSError:
        return [], reading.size
    start = reading.size if reading.size <= size else 0
    if start == size:
        return [], size
    with file.open("rb") as source:
        source.seek(start)
        raw = source.read(size - start)
    end = raw.rfind(b"\n")
    if end < 0:
        return [], start
    runs = [run for run in (_finished_run(line, file) for line in raw[: end + 1].splitlines()) if run]
    return runs, start + end + 1


def _ask_model(text: str, project: str, open_texts: list[str], call: Call, model: str) -> dict | None:
    listing = "\n".join(f"{number}. {item}" for number, item in enumerate(open_texts, 1)) or "(nenhuma)"
    body = {
        "model": model,
        "messages": [
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": f"PROJETO: {project}\n\nABERTAS deste projeto:\n{listing}\n\n"
                                        f"RESPOSTA DO ASSISTENTE:\n{text[:TEXT_LIMIT]}"},
        ],
        "stream": False,
        "think": False,
        "format": response_schema(len(open_texts)),
        "keep_alive": "2m",
        "options": {"temperature": 0, "num_predict": 1500},
    }
    answer = call("/api/chat", body)
    content = ((answer.get("message") or {}).get("content") or "") if isinstance(answer, dict) else ""
    try:
        parsed = json.loads(content)
    except ValueError:
        return None
    return parsed if isinstance(parsed, dict) else None


def _index(value, count: int) -> int | None:
    return value if isinstance(value, int) and not isinstance(value, bool) and 1 <= value <= count else None


def _proves(proof: str, response: str) -> bool:
    quoted = normal(proof)
    return len(quoted) >= MIN_PROOF_LENGTH and quoted in normal(response) and bool(COMPLETION.search(proof))


def extract(text: str, project: str, open_texts: list[str], call: Call, model: str) -> Extraction:
    reply = _ask_model(text, project, open_texts, call, model)
    if reply is None:
        return Extraction()
    tasks = [task for task in reply.get("todo") or [] if isinstance(task, dict) and str(task.get("text", "")).strip()]
    tasks = tasks[:MAX_TASKS]
    repeated = {_index(task.get("open"), len(open_texts)) for task in tasks} - {None}
    tasks = [task for task in tasks if _index(task.get("open"), len(open_texts)) not in repeated]
    resolved = set()
    for claim in reply.get("resolved") or []:
        if not isinstance(claim, dict):
            continue
        number = _index(claim.get("number"), len(open_texts))
        if number is not None and number not in repeated and _proves(str(claim.get("proof") or ""), text):
            resolved.add(number)
    return Extraction(str(reply.get("done") or "").strip(), tasks, sorted(resolved))


def _apply(store: Store, run: FinishedRun, project: str, call: Call, model: str) -> int:
    open_items = store.open_items(project)
    result = extract(run.text, project, [item.text for item in open_items], call, model)
    texts = [str(task.get("text", "")) for task in result.tasks]
    for number in result.resolved:
        target = open_items[number - 1]
        if not any(similar(target.text, text) for text in texts):
            store.close(target.id, DONE, run.time)
    added = 0
    for task in result.tasks:
        if store.add(project, str(task.get("text", "")), str(task.get("command", "")), run.session, run.time,
                     item_type=str(task.get("type") or TASK)):
            added += 1
    if result.done and not is_secret(project, result.done):
        store.sessions[run.session] = Run(project, result.done, run.time)
    return added


def _first_read_start(file: Path) -> int:
    try:
        return max(0, file.stat().st_size - FIRST_READ_BYTES)
    except OSError:
        return 0


def collect(store: Store, call: Call, model: str, folders: list[Path], root: Path | None = None,
            now: float | None = None, days: float = LOOKBACK_DAYS) -> int:
    now = now or time.time()
    since = now - days * 86400
    watched = resolved_folders(folders)
    added = 0
    for file in transcripts(root or claude_projects_root(), watched, since=since):
        key = str(file)
        first = key not in store.readings
        reading = store.readings.get(key) or Reading(_first_read_start(file))
        runs, until = new_runs(file, reading)
        recent = [run for run in runs if run.time >= since]
        if first:
            recent = recent[-RUNS_ON_FIRST_READ:]
        if not recent:
            store.readings[key] = Reading(until, reading.last)
            continue
        for run in recent:
            store.answered(run.session, run.time)
            project = project_of(run.cwd, watched)
            if project and not is_secret(project):
                added += _apply(store, run, project, call, model)
        store.readings[key] = Reading(until, recent[-1].uuid)
    return added
