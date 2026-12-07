#!/usr/bin/env python3
"""Apply a frozen, researcher-authored demonstration variant to a live OpenCode payload.

No example tools are executed: the result is an outbound request only.
The optional renderer check requires the official tml-renderers package.
"""
import argparse
import copy
import hashlib
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
VARIANTS = {
    'A': 'variant-a-v3-only.json',
    'B': 'variant-b-native-original.json',
    'C': 'variant-c-native-contrastive.json',
    'D': 'variant-d-rule-only.json',
}


def read(path):
    return json.loads(Path(path).read_text())


def validate_history(history):
    seen, pending = set(), set()
    for message in history:
        if message['role'] == 'assistant' and message.get('tool_calls'):
            if pending:
                raise ValueError('Previous demonstration calls are still pending')
            for call in message['tool_calls']:
                if call['id'] in seen:
                    raise ValueError('Duplicate historical call ID')
                seen.add(call['id'])
                pending.add(call['id'])
                if not isinstance(json.loads(call['function']['arguments']), dict):
                    raise ValueError('Tool arguments must decode to an object')
        elif message['role'] == 'tool':
            pending.remove(message['tool_call_id'])
        elif pending:
            raise ValueError('Incomplete demonstration tool observations')
    if pending:
        raise ValueError('Unresolved demonstration calls')
    return seen


def compose(payload, variant):
    """Preserve live messages, parameters, and schemas; insert examples only into model context."""
    response = copy.deepcopy(payload)
    messages = response['messages']
    leading = next((i for i, m in enumerate(messages) if m['role'] != 'system'), None)
    if leading is None or leading == 0 or messages[leading]['role'] != 'user':
        raise ValueError('Expected leading OpenCode system message(s), then the active user task')
    if variant['insert_before'] != 'first active user message':
        raise ValueError('Unexpected history insertion policy')
    history = copy.deepcopy(variant['history'])
    demo_ids = validate_history(history)
    live_ids = {c['id'] for m in messages[leading:] for c in m.get('tool_calls', [])}
    if demo_ids & live_ids:
        raise ValueError('Historical/live call IDs overlap; namespace the active history first')
    appendix = variant['system_appendix']
    if appendix:
        system = messages[leading - 1]
        if isinstance(system['content'], str):
            system['content'] += '\n\n' + appendix
        else:
            if system['content'][-1]['type'] != 'text':
                raise ValueError('Expected final system content part to be text')
            system['content'][-1]['text'] += '\n\n' + appendix
    messages[leading:leading] = history
    assert messages[leading + len(history):] == payload['messages'][leading:]
    assert {k: v for k, v in response.items() if k != 'messages'} == {k: v for k, v in payload.items() if k != 'messages'}
    return response


def normalize(messages):
    """Same reasoning-field canonicalization as the repository's render_targets.py."""
    native = copy.deepcopy(messages)
    for m in native:
        if m['role'] == 'assistant':
            reasoning = m.pop('reasoning', None)
            blocks = m.pop('reasoning_details', None)
            if not reasoning:
                reasoning = ''.join(x.get('text', '') for x in blocks or [] if x.get('type') == 'reasoning.text')
            if reasoning:
                if m.get('reasoning_content') and m['reasoning_content'] != reasoning:
                    raise ValueError('Conflicting reasoning fields')
                m['reasoning_content'] = reasoning
    return native


def render_native(payload, effort=0.7):
    """Return official Inkling2 completion input token IDs. No sampling or API call."""
    from tml_renderers import chat, renderers
    renderer = renderers.Inkling2(effort)
    data = chat.MessageList.from_openai_chat_dicts(normalize(payload['messages']), tools=payload['tools'])
    spans, _ = renderer.render_for_completion(data)
    return [t for s in spans for t in s.span.tokens]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('live_payload', type=Path, help='Captured live OpenCode request, including frozen V3 and tools')
    parser.add_argument('--variant', choices=VARIANTS, default='C')
    parser.add_argument('--out', type=Path, required=True)
    parser.add_argument('--case', help='Optional supplied imitation/near-transfer case ID. Replaces only the active history; reference calls stay out of the request.')
    parser.add_argument('--native-tokens', type=Path, help='Optional native token output; requires the official renderer')
    args = parser.parse_args()
    payload = read(args.live_payload)
    if args.case:
        row = next(r for r in read(HERE / 'near-transfer-cases.json')['cases'] if r['id'] == args.case)
        leading = next(i for i, m in enumerate(payload['messages']) if m['role'] != 'system')
        # Worktree and active environment path must agree with row['active_root'] before use.
        payload['messages'][leading:] = copy.deepcopy(row['input_messages'])
    response = compose(payload, read(HERE / VARIANTS[args.variant]))
    args.out.write_text(json.dumps(response, ensure_ascii=False, indent=2) + '\n')
    if args.native_tokens:
        ids = render_native(response)
        args.native_tokens.write_text(json.dumps(ids) + '\n')
        print('Native prefix tokens:', len(ids))
    print(f'Wrote {args.out}; variant {args.variant}; {len(response["messages"])} messages')


if __name__ == '__main__':
    main()
