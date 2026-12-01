"""Submit your chosen image and prompt to the internal Ising service."""
import argparse
import base64
import json
import mimetypes
from pathlib import Path
import sys
import urllib.error
import urllib.request

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('--image', type=Path, default=Path('images/t1-comparison.png'))
parser.add_argument('--prompt-file', type=Path, default=Path('prompt.txt'))
parser.add_argument('--output', type=Path, help='Optional output filename; default preserves earlier analyses.')
parser.add_argument('--endpoint', required=True, help='URL of your own compatible image-analysis service')
args = parser.parse_args()
if args.output is None:
    args.output = Path('analysis.md')
    number = 2
    while args.output.exists():
        args.output = Path(f'analysis-{number}.md')
        number += 1
if args.output.exists():
    parser.error('Output exists; choose a new --output filename to preserve earlier results.')
try:
    raw = args.image.read_bytes()
    prompt = args.prompt_file.read_text()
except FileNotFoundError:
    parser.error('Image or prompt file is missing. The supplied plots are under images/ and the prompt files sit beside this script.')
except OSError as error:
    parser.error(str(error))
mime = mimetypes.guess_type(args.image.name)[0]
if mime not in ('image/png', 'image/jpeg') or not 0 < len(raw) <= 8 * 1024 * 1024:
    parser.error('Choose a PNG/JPEG image no larger than 8 MiB.')
if not prompt.strip() or len(prompt) > 16000:
    parser.error('Use a nonempty prompt up to 16000 characters.')
request = urllib.request.Request(args.endpoint,
    data=json.dumps({'image': base64.b64encode(raw).decode(), 'mime': mime, 'prompt': prompt}).encode(),
    headers={'Content-Type': 'application/json'}, method='POST')
print('Submitting image and prompt to NVIDIA Ising; waiting for a live response...', flush=True)
try:
    with urllib.request.urlopen(request, timeout=330) as response:
        result = json.load(response)
except urllib.error.HTTPError as error:
    print('Ising service error:', error.read().decode(), file=sys.stderr)
    sys.exit(1)
except (ValueError, UnicodeDecodeError):
    print('Ising returned an unreadable response. Retry the request.', file=sys.stderr)
    sys.exit(1)
except (urllib.error.URLError, TimeoutError):
    print('Ising service unavailable or timed out. Ask the instructor to check it.', file=sys.stderr)
    sys.exit(1)
if not isinstance(result, dict) or not all(isinstance(result.get(key), str) and result[key].strip() for key in ('model', 'answer')):
    print('Ising returned no usable analysis. Retry the request.', file=sys.stderr)
    sys.exit(1)
print(result['answer'])
try:
    with args.output.open('x') as output:
        output.write('# Ising image analysis\n\nModel: `' + result['model'] + '`\n\n## Prompt\n\n' + prompt + '\n\n## Response\n\n' + result['answer'] + '\n')
except OSError:
    print('The answer is shown above, but could not be saved. Choose a writable, unused --output filename.', file=sys.stderr)
    sys.exit(1)
print('\nSaved:', args.output)
if result.get('finish_reason') == 'length':
    print('The response reached its token limit; try a more focused prompt.')
