"""Opt-in live acceptance: python -m zivra.ai.acceptance --help."""
import argparse
import json
from pathlib import Path
import re
import sys
from tempfile import TemporaryDirectory
from time import monotonic

from PySide6.QtCore import QCoreApplication, QEventLoop, QTimer

from zivra.ai.conversation import Turn, messages
from zivra.ai.ollama import Ollama
from zivra.ai.orchestration import Objective, Request, Source
from zivra.config import Settings
from zivra.core.assistant import Assistant
from zivra.core.proposals import execute
from zivra.memory.embeddings import OllamaEmbeddings
from zivra.memory.knowledge import Knowledge
from zivra.memory.personal import PersonalMemory, Record
from zivra.tools.local import Context


def require(condition, message):
    if not condition:
        raise ValueError(message)


class Probe:
    """Run one real Qt provider operation at a time with a bounded nested event loop."""
    def __init__(self, provider, model):
        self.provider = provider
        self.model = model

    def call(self, start, stop=False):
        loop = QEventLoop()
        pieces, proposals, errors = [], [], []
        first = None
        began = monotonic()
        cancel = QTimer(singleShot=True)
        cancel.timeout.connect(self.provider.cancel)

        def receive(text):
            nonlocal first
            if first is None:
                first = monotonic() - began
                if stop:
                    cancel.start(0)
            pieces.append(text)

        def done(error):
            errors.append(error)
            loop.quit()

        self.provider.delta.connect(receive)
        self.provider.proposal.connect(proposals.append)
        self.provider.finished.connect(done)
        try:
            start()
            if not errors:
                loop.exec()  # Ollama enforces a request deadline.
        finally:
            cancel.stop()
            self.provider.finished.disconnect(done)
            self.provider.proposal.disconnect(proposals.append)
            self.provider.delta.disconnect(receive)
        error = errors[0]
        if stop:
            require(first is not None and error == "Request stopped.", "Stream did not stop after first text.")
        elif error:
            raise ValueError(error)
        return {"response":"".join(pieces), "first_text_s":first, "elapsed_s":monotonic()-began,
                "metrics":dict(self.provider.metrics)}, proposals

    def chat(self, context, tools=False, stop=False):
        return self.call(lambda: self.provider.generate(self.model, context, 0, 256, 120, allow_tools=tools), stop)


STAGES = ("discovery", "chat", "follow_up", "stream_cancel", "memory", "embeddings",
          "cited_answer", "structured", "programming", "proposal_rejected", "proposal_approved", "objective", "recovery")
MODEL_STAGES = set(STAGES) - {"discovery", "memory", "embeddings"}


def seed_documents(root):
    library = Knowledge(root)
    for name, text in (("schedule.txt", "The robotics club meets on Thursday at noon."),
                       ("orchard.txt", "Apple trees produce fruit after flowering.")):
        source = root / name
        source.write_text(text, encoding="utf-8")
        library.import_file(source)
    return library


def exercise(stage, probe, embedding, root, assistant):
    client = probe.provider
    if stage == "discovery":
        probe.call(client.discover)
        return {"installed": client.available}
    if stage in MODEL_STAGES:
        probe.call(client.discover)
        require(probe.model in client.available, "Chat model missing from local catalog.")

    if stage in ("chat", "follow_up"):
        question = "Remember the synthetic codeword ORCHID. Acknowledge briefly."
        answer, _ = probe.chat(messages("Answer concisely.", [], question))
        require(answer["response"].strip(), "Empty chat response.")
        if stage == "follow_up":
            answer, _ = probe.chat(messages("Answer concisely.", [Turn(question, answer["response"])],
                                            "What was the codeword?"))
            require("orchid" in answer["response"].lower(), "Follow-up did not recover ORCHID.")
        return answer
    if stage == "stream_cancel":
        result, _ = probe.chat(messages("Write a long response.", [], "Explain the lifecycle of a tree."), stop=True)
        return result
    if stage == "recovery":
        try:
            probe.chat([{"role": "user", "content": {"invalid_fixture": True}}])
        except ValueError:
            pass
        else:
            raise ValueError("Provider accepted the invalid message fixture.")
        result, _ = probe.chat(messages("Answer briefly.", [], "Name a tree."))
        require(result["response"].strip(), "No response after provider failure.")
        return result
    if stage == "structured":
        result, _ = probe.chat(messages("Return only one JSON object.", [], 'Return the key "total" with integer value 7.'))
        require(json.loads(result["response"]) == {"total": 7}, "Unexpected structured answer.")
        return result
    if stage == "programming":
        result, _ = probe.chat(messages("Answer with the integer only.", [], "In Python what does sum(range(4)) return?"))
        require(result["response"].strip() == "6", "Expected the integer 6.")
        return result
    if stage in ("memory", "objective"):
        memory = PersonalMemory(root)
        memory.enable(True)
        memory.save([Record("Fact", "Robotics club", "Robotics meets Thursday."),
                     Record("Note", "Garden", "Pear seedlings need light.")])
        require(memory.records("robotics")[0][1].title == "Robotics club", "Incorrect memory ranking.")
        if stage == "memory":
            return {"top_title": "Robotics club"}
    if stage in ("embeddings", "cited_answer", "objective"):
        library = seed_documents(root)
        if stage == "embeddings":
            embedder = OllamaEmbeddings(embedding)
            for doc, _ in library.documents():
                require(library.index_batch(doc, embedder) == 1, "Expected one vector per document.")
            query = "When do robot enthusiasts assemble?"
            hits = library.ranked(None, query, provider=embedder)
            require(hits and hits[0].document == "schedule.txt", "Semantic query missed the schedule.")
            return {"model_identity": embedder.key, "query": query, "ranking": [h.document for h in hits]}
        if stage == "cited_answer":
            hits = library.ranked(None, "robotics")
            hit = hits[0]
            answer, _ = probe.chat(messages("Use only this evidence. Include the citation [Passage 1].", [],
                                   f"When does robotics meet? [Passage {hit.number}] {hit.text}"))
            require("thursday" in answer["response"].lower() and "[passage 1]" in answer["response"].lower(),
                    "Answer lacks the expected day or passage citation.")
            return dict(source=hit.document, **answer)
        task = Objective(Request("Compare robotics documents and memory", frozenset({Source.KNOWLEDGE, Source.MEMORY}),
                                 probe.model, temporary=False))
        while task.next_step.kind == "read":
            task.read(task.next_step, Context(root, assistant.plugins.execute))
        step = task.next_step
        answer, _ = probe.chat(task.model_input(step))
        task.check()
        require(answer["response"].strip(), "Empty objective synthesis.")
        task.complete(step, answer["response"])
        return dict(steps=task.cursor, **answer)
    _, proposals = probe.chat(messages("Propose exactly one native function call.", [],
                                       "Call system_get_status with empty arguments now."), tools=True)
    require(len(proposals) == 1 and proposals[0].name == "system_get_status", "Expected one native status proposal.")
    if stage == "proposal_approved":
        value = execute(proposals[0], assistant.dispatch_reviewed, approved=True)
        require("RAM:" in value, "Missing trusted system report.")
    else:
        try:
            execute(proposals[0], assistant.dispatch_reviewed, approved=False)
        except PermissionError:
            pass
        else:
            raise ValueError("Rejection failed.")
    return {"tool": proposals[0].name}


def live(chat, embedding, provider=None, stages=STAGES):
    app = QCoreApplication.instance() or QCoreApplication([])
    client = provider or Ollama()
    probe = Probe(client, chat)
    events = []
    for stage in dict.fromkeys(stages):
        if stage not in STAGES:
            raise ValueError("Unknown acceptance stage.")
        began = monotonic()
        try:
            with TemporaryDirectory(prefix="zivra-acceptance-") as directory:
                root = Path(directory)
                assistant = Assistant(Settings(root))
                try:
                    details = exercise(stage, probe, embedding, root, assistant)
                finally:
                    client.cancel()
                    assistant.shutdown()
                    app.processEvents()
            events.append(dict(stage=stage, status="passed", details=details))
        except Exception as error:
            events.append(dict(stage=stage, status="failed", error=str(error)))
        events[-1]["seconds"] = monotonic() - began
    passed = {event["stage"] for event in events if event["status"] == "passed"}
    return {"dataset": "zivra-live-v2", "endpoint": client.base, "chat_model": chat,
            "embedding_model": embedding, "temperature": 0, "output_limit": 256, "events": events,
            "ai_gate": {"verified": {"chat", "embeddings"} <= passed},
            "passed": bool(events) and len(passed) == len(events)}


def main():
    parser = argparse.ArgumentParser(description="Verify installed models on loopback with isolated synthetic data.")
    parser.add_argument("--chat", required=True)
    parser.add_argument("--embedding", required=True)
    parser.add_argument("--stage", action="append", choices=STAGES, help="Repeat to select stages. Default: all.")
    args = parser.parse_args()
    report = live(args.chat, args.embedding, stages=args.stage or STAGES)
    for event in report["events"]:
        print(f"{event['status'].upper()}  {event['stage']}  {event.get('error','')}", file=sys.stderr)
    print(json.dumps(report, indent=2))
    return 0 if report["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
