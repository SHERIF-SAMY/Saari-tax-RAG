"""Talk to Saari in the terminal. Usage: python -m saari ["question"]

With a question, it answers once. Without one, it opens a chat that remembers the earlier questions.
"""
import sys

from langgraph.checkpoint.memory import InMemorySaver

from saari.answering.graph import build


def show(result):
    print(f"\n{result['answer']}\n")
    for c in result['citations']:
        print(f"[{c['n']}] {c['cite']}، صفحة {'، '.join(map(str, c['pages']))}")
        for quote in c['quotes']:
            print(f'    "{quote}"')


if __name__ == '__main__':
    graph, thread = build(checkpointer=InMemorySaver()), {'configurable': {'thread_id': 'terminal'}}
    if len(sys.argv) > 1:
        show(graph.invoke({'question': ' '.join(sys.argv[1:])}, thread)['result'])
    else:
        while question := input('\n> ').strip():
            show(graph.invoke({'question': question}, thread)['result'])
