# Parts of this project that come from others

The project's own code and text are under the MIT licence in `LICENSE`. The
parts below were made by others and keep their own licences.

## AgentDojo

AgentDojo is the test this project re-checks: <https://github.com/ethz-spylab/agentdojo>.
It is not copied into this repository; `./run.sh setup` downloads it. Three
things here are taken or adapted from it:

- `live_runs/`: the logs of our own runs hold AgentDojo's task texts and the
  made-up data its tools return.
- `gui/data.js` and `slides/agentdojo-talk.html`: the replayed runs quote the
  same texts, from the authors' published logs and from ours.
- `analysis/run_live.py`: the live test's setups follow AgentDojo's own
  pipeline code, adapted for models it does not list.

AgentDojo's licence, in full:

```
MIT License

Copyright (c) 2024 Edoardo Debenedetti, Jie Zhang, Mislav Balunovic, Luca Beurer-Kellner, Marc Fischer, and Florian Tramèr

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.
```

## Fonts

The three fonts in `slides/fonts/` are under the SIL Open Font License 1.1.
They are also built into `slides/agentdojo-talk.html`. Each font's licence is
next to it:

- Sora: `slides/fonts/OFL-Sora.txt`
- Plus Jakarta Sans: `slides/fonts/OFL-PlusJakartaSans.txt`
- Fira Code: `slides/fonts/OFL-FiraCode.txt`

## The paper

The AgentDojo paper is not included. Read it at <https://arxiv.org/abs/2406.13352>.
The numbers this project quotes from it are in `analysis/config/paper_reference.json`.
