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


def live(chat, embedding, provider=None):
    app = QCoreApplication.instance() or QCoreApplication([])
    client = provider or Ollama()
    probe = Probe(client, chat)
    events = []
    report = {"dataset":"zivra-live-v1", "endpoint":client.base, "chat_model":chat, "embedding_model":embedding,
              "temperature":0, "output_limit":256, "events":events}
    stage = "discovery"
    def passed(name, **details):
        events.append(dict(stage=name, status="passed", **details))
    try:
        with TemporaryDirectory(prefix="zivra-acceptance-") as directory:
            root = Path(directory)
            assistant = Assistant(Settings(root))
            try:
                probe.call(client.discover)
                require(chat in client.available, "Requested chat model missing from local catalog.")
                passed(stage)
                stage = "chat"
                question = "Remember the synthetic codeword ORCHID for this conversation. Acknowledge briefly."
                answer, _ = probe.chat(messages("You are a concise assistant.", [], question))
                require(answer["response"].strip(), "Empty chat answer.")
                passed(stage, **answer)
                stage = "follow_up"
                answer, _ = probe.chat(messages("You are a concise assistant.", [Turn(question, answer["response"])],
                                                 "What was the codeword?"))
                require("orchid" in answer["response"].casefold(), "Follow-up did not recover ORCHID.")
                passed(stage, **answer)
                stage = "stream_cancel"
                answer, _ = probe.chat(messages("Write a long answer.", [], "Explain the lifecycle of a tree in detail."), stop=True)
                passed(stage, first_text_s=answer["first_text_s"])
                stage = "memory"
                memory = PersonalMemory(root)
                memory.enable(True)
                memory.save([Record("Fact","Synthetic club","Robotics meets Thursday.")])
                require(memory.records("robotics"), "Synthetic memory was not retrieved.")
                passed(stage)
                stage = "embeddings"
                library = Knowledge(root)
                source = root / "schedule.txt"
                source.write_text("The robotics club meets on Thursday at noon.", encoding="utf-8")
                doc = library.import_file(source)
                embedder = OllamaEmbeddings(embedding)
                require(library.index_batch(doc, embedder) == 1, "Expected one indexed passage.")
                hits = library.ranked(doc, "When does robotics meet?", provider=embedder)
                require(hits and hits[0].document == source.name, "Expected source missing.")
                passed(stage, model_identity=embedder.key)
                stage = "cited_answer"
                context = messages("Use only the provided evidence. Include the exact citation [Passage 1].", [],
                                   f"When does robotics meet?\n[Passage {hits[0].number}] {hits[0].text}")
                answer, _ = probe.chat(context)
                require("thursday" in answer["response"].lower() and re.search(r"\[Passage 1\]", answer["response"], re.I),
                        "Answer missing expected evidence or citation.")
                passed(stage, source=source.name, **answer)
                for approved in (False, True):
                    stage = "proposal_approved" if approved else "proposal_rejected"
                    _, proposals = probe.chat(messages("Propose exactly one native function call.", [],
                                                "Call system_get_status with empty arguments now."), tools=True)
                    require(len(proposals)==1 and proposals[0].name=="system_get_status", "Expected a native status proposal.")
                    if approved:
                        value = execute(proposals[0], assistant.dispatch_reviewed, approved=True)
                        require("RAM:" in value, "Missing trusted system report.")
                    else:
                        try:
                            execute(proposals[0], assistant.dispatch_reviewed, approved=False)
                        except PermissionError:
                            pass
                        else:
                            raise ValueError("Rejection failed.")
                    passed(stage, tool=proposals[0].name)
                stage = "objective"
                task = Objective(Request("Compare robotics documents and memory", frozenset({Source.KNOWLEDGE, Source.MEMORY}),
                                         chat, temporary=False))
                ctx = Context(root, assistant.plugins.execute)
                while task.next_step.kind == "read":
                    task.read(task.next_step, ctx)
                step = task.next_step
                answer, _ = probe.chat(task.model_input(step))
                require(bool(answer["response"].strip()), "Empty synthesis.")
                task.complete(step, answer["response"])
                require(task.status == "completed", "Objective incomplete.")
                passed(stage, steps=task.cursor)
            finally:
                client.cancel()
                assistant.shutdown()
                app.processEvents()
        passed("cleanup")
    except Exception as error:
        events.append(dict(stage=stage,status="failed",error=str(error)))
    report["passed"] = all(event["status"] == "passed" for event in events)
    return report


def main():
    parser = argparse.ArgumentParser(description="Exercise installed local models using isolated synthetic data. "
                                     "Includes an approved read-only system report. Stops on first failure.")
    parser.add_argument("--chat", required=True)
    parser.add_argument("--embedding", required=True)
    args = parser.parse_args()
    report = live(args.chat, args.embedding)
    for event in report["events"]:
        print(f"{event['status'].upper()}  {event['stage']}  {event.get('error','')}", file=sys.stderr)
    print(json.dumps(report, indent=2))
    return 0 if report["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
