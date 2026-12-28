"""The desk of customer service. Usage: python -m saari.support              open questions
                                       python -m saari.support ID "answer"   answer one; the user finds it in the session
"""
import sys

from saari.chats import Chats

if __name__ == '__main__':
    chats = Chats()
    if len(sys.argv) > 2:
        chats.answer_handoff(int(sys.argv[1]), ' '.join(sys.argv[2:]))
    for h in chats.open_handoffs():
        print(f"{h['id']}  {h['created_at']:%Y-%m-%d %H:%M}  ({h['action']})  {h['question']}\n    {h['summary'] or ''}")
