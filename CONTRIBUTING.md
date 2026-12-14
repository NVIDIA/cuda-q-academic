Contributing
------------

Please use the following guidelines when contributing to this project. 

Before contributing significant changes, please begin a discussion of the
desired changes via a GitHub Issue to prevent doing unnecessary or overlapping
work.

## License

The preferred license for source code contributed to this project is the Apache
License 2.0 (https://www.apache.org/licenses/LICENSE-2.0) and for
documentation, including Jupyter notebooks and text documentation, is the
Creative Commons Attribution 4.0 International (CC BY-NC 4.0)
(https://creativecommons.org/licenses/by-nc/4.0/deed.en). Contributions under other,
compatible licenses will be considered on a case-by-case basis.

Contributions must include a "signed off by" tag in the commit message for the
contributions asserting the signing of the developers certificate of origin
(https://developercertificate.org/). A GPG-signed commit with the "signed off
by" tag is preferred.

## Styling

Please use the following style guidelines when making contributions.

### Jupyter Notebooks & Markdown

* When they appear inline with the text; directive names, clauses, function or
  subroutine names, variable names, file names, commands and command-line
  arguments should appear between two back ticks.
* Code blocks should begin with three back ticks and end with three back ticks.
* Emphasis, including quotes made for emphasis and introduction of new terms
  should be highlighted between a single pair of asterisks
* A level 1 heading should appear at the top of the notebook as the title of
  the notebook.
.

### Adding a Markdown lesson and its Jupyter notebook

Create a folder for the lesson inside its module. Keep the explanation in
`lesson.md`, runnable Python in `scripts/`, and figures in `images/`. Link the lesson
from the module README. Add an entry to `curriculum.json` with
`source_kind` set to `local_markdown` and `repo_path` set to the lesson Markdown
path relative to the repository root. Point `link` at the Markdown lesson.
The notebook builder discovers every `local_markdown` entry.

Use a Jupytext Markdown lesson such as [LCU](qis-examples/lcu-block-encoding/lesson.md)
as the template. Keep the Jupytext kernel header inside an HTML comment so Markdown previews open without a metadata table. Wrap the SPDX code fence in a separate HTML comment so the lesson title appears first in Markdown. The CI converter restores that fence as notebook cell zero. Preserve the Academic intro fields,
commented Colab setup, and `run_script` helper. Update the exercise helper’s lesson directory, the Colab folder, and the packages
for the lesson. List one glossary concept per bullet under **Key Terminology**.
Keep both commented cells under **Optional Google Colab setup**. The first installs packages
and downloads files. The second selects the downloaded lesson folder after a
restart. Local Jupyter and Brev users skip both. Under **All environments**, define
`run_script` so it locates the exercises from either the module folder or the lesson folder.
Ordinary Markdown contains the prose, equations, and local figures.
Use a bordered table with a green highlight for exercises. For the open-ended AI
project, use the purple heading marker 🟪, background `#f4edf9`, and border
`#8451a6`. The marker and table boundary also distinguish the sections in
previews that strip inline styles. Leave a blank line around the Markdown inside
the cell. For shell examples inside boxes use `<pre><code>…</code></pre>` so
Jupytext keeps the entire exercise together.

````markdown
<table><tbody><tr><td align="left" bgcolor="#edf7e5" style="background-color: #edf7e5; color: #172016; border-left: 5px solid #589326; padding: 1em;">

### <span aria-hidden="true" style="display:none">🟩 </span>Exercise 1 — predict the reference energy

![Reference state circuit](images/reference.svg)

Predict the energy and compare it with the script output.

</td></tr></tbody></table>

[Exercise script](scripts/reference_energy.py)

```python
run_script("scripts/reference_energy.py")
```
````

### Editing an existing Markdown lesson

- **Text, figures, and exercise order.** Edit `lesson.md` and its local figures.
  Move the exercise link and its fenced Python cell together when reordering an
  exercise. Update `curriculum.json` if the title, prerequisites, keywords,
  summary, or track membership changes.
- **Exercise code.** Edit the file in `scripts/`. A code-only change is sufficient
  to trigger a fresh build on push. To add or rename an exercise script, use the
  exact label `[Exercise script](scripts/filename.py)` on its own line outside
  the box, followed by the fenced Python cell shown above. Both paths are
  relative to the lesson folder. CI discovers scripts from these links. A numeric
  filename prefix is optional. Helpers imported by an exercise are tested through
  that exercise.
- **Submitting and reviewing.** Edit the Markdown and scripts, then use the local
  build commands below to refresh the clean notebook in the module folder. Include
  it in your branch for review. CI independently regenerates and tests the notebook.

### Opening the generated notebooks

Open `<module>/<lesson>.ipynb` alongside the other notebooks in its module on GitHub or GitLab.
The QIS Examples and Chemistry module READMEs link to both editions.
The clean notebook, its scripts and its figures travel together with the repository.
The private CI artifacts also include an executed copy and an HTML preview.

In GitLab, open **Build → Pipelines**, select the pipeline for your commit,
and open **test:notebooks:markdown → Job artifacts → Download**. Extract the
ZIP and open `lesson-artifacts/<module>/<lesson>.executed.ipynb` in
Jupyter to inspect the outputs. Open the sibling `<lesson>.ipynb` for a fresh run.
Keep the extracted folders together so script and lesson links resolve.

In Colab, open the clean notebook, select a GPU runtime, and uncomment and run
the setup cell. Like the Academic notebook template, it installs the packages
and downloads the public CUDA-Q Academic repository archive automatically. It
extracts this lesson’s scripts, figures, and supporting files. Restart the
session, then uncomment and run the folder-selection cell before the shared initialization cell. For a feature-branch lesson whose
files have yet to reach public `main`, use the extracted CI artifact in Jupyter
to test that branch’s exact scripts.

### Testing the Markdown lessons in CI

Commit the Markdown, scripts, figures, and catalog entry. On every created
pipeline, `build:notebooks:markdown` runs the converter unit tests and builds
all lessons marked `local_markdown`. The build job saves the clean notebooks
with their source files. The dependent GPU job `test:notebooks:markdown`
downloads that artifact, executes each notebook from the module folder in a fresh
kernel, and saves the outputs. A second job, `test:scripts:markdown`, independently
runs each linked exercise from the same build. Both checks must pass.

On a push or manual pipeline for `main`, `publish:notebooks:markdown` takes
the clean notebooks from the build artifact after the test stage passes. It
places each one at `<module>/<lesson>.ipynb` and commits any changes
to `main`. Publication uses a normal fast-forward push, skips superseded
pipelines, and makes no commit when the notebooks already match. The public
GitHub repository receives these files through the project's GitLab-to-GitHub
main-branch mirror.

For automatic updates, enable **Settings → CI/CD → Job token permissions →
Allow Git push requests to the repository** on the source GitLab project. The
pipeline initiator needs push access to protected `main`. Check the project's
push mirror status after publication. A manual pipeline on `main` can retry a
failed publication. See [GitLab job-token push permissions](https://docs.gitlab.com/ci/jobs/ci_job_token/#allow-git-push-requests-to-your-project-repository).

To reproduce the jobs locally, use Python 3.11 or later for the tests and a
Jupyter kernel with CUDA-Q, CUDA-Q Algorithms, NumPy and PySCF for execution.
The Dynamics exercises require a GPU.

```bash
python -m pip install jupytext==1.19.8
python -m unittest discover -s utilities/tests -p 'test_lesson_to_notebook.py'
python utilities/lesson_to_notebook.py
python utilities/lesson_to_notebook.py --test-scripts
python utilities/lesson_to_notebook.py --execute-built
python ci/place_lesson_notebooks.py
```

For an optional local check of one lesson, pass its `lesson.md` path to all three
`lesson_to_notebook.py` commands. Use
`--kernel NAME` when executing with a named local kernel.

## Contributing Labs/Modules

A module should have the following directory structure:

* The base of the module should contain a START_HERE file with a brief
  introduction to the module and links to the individual labs for each
  language translation and programming language available.

## Attribution

Portions adopted from https://github.com/OpenACC/openacc-training-materials/blob/master/CONTRIBUTING.md

## Signing Your Work

* We require that all contributors "sign-off" on their commits. This certifies that the contribution is your original work, or you have rights to submit it under the same license, or a compatible license.

  * Any contribution which contains commits that are not Signed-Off will not be accepted.

* To sign off on a commit you simply use the `--signoff` (or `-s`) option when committing your changes:
  ```bash
  $ git commit -s -m "Add cool feature."
  ```
  This will append the following to your commit message:
  ```
  Signed-off-by: Your Name <your@email.com>
  ```

* Full text of the DCO:

  ```
    Developer Certificate of Origin
    Version 1.1
    
    Copyright (C) 2004, 2006 The Linux Foundation and its contributors.
    1 Letterman Drive
    Suite D4700
    San Francisco, CA, 94129
    
    Everyone is permitted to copy and distribute verbatim copies of this license document, but changing it is not allowed.
  ```

  ```
    Developer's Certificate of Origin 1.1
    
    By making a contribution to this project, I certify that:
    
    (a) The contribution was created in whole or in part by me and I have the right to submit it under the open source license indicated in the file; or
    
    (b) The contribution is based upon previous work that, to the best of my knowledge, is covered under an appropriate open source license and I have the right under that license to submit that work with modifications, whether created in whole or in part by me, under the same open source license (unless I am permitted to submit under a different license), as indicated in the file; or
    
    (c) The contribution was provided directly to me by some other person who certified (a), (b) or (c) and I have not modified it.
    
    (d) I understand and agree that this project and the contribution are public and that a record of the contribution (including all personal information I submit with it, including my sign-off) is maintained indefinitely and may be redistributed consistent with this project or the open source license(s) involved.
  ```
