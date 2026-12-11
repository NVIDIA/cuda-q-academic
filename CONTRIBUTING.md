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
as the template. Keep its Python kernel header, SPDX cell, Academic intro fields,
commented Colab setup, and `run_script` helper. Update the Colab folder and packages
for the lesson. List one glossary concept per bullet under **Key Terminology**.
Put the learner’s Colab setup instruction immediately before the commented cell.
Ordinary Markdown contains the prose, equations, and local figures.
Use a green GitHub alert for each exercise and for the **Open-ended AI coding project**.

````markdown
> [!TIP]
> ### Exercise 1 — predict the reference energy
>
> ![Reference state circuit](images/reference.svg)
>
> Predict the energy and compare it with the script output.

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
  the alert, followed by the fenced Python cell shown above. Both paths are
  relative to the lesson folder. CI discovers scripts from these links. A numeric
  filename prefix is optional. Helpers imported by an exercise are tested through
  that exercise.
- **Submitting and reviewing.** Commit the edited sources. Leave generated
  notebooks in the Git-ignored `lesson-artifacts/` directory. Push your branch
  and open the pipeline for that commit to review its generated notebook.

### Opening the generated notebooks

The Chemistry module README’s **Jupyter notebook** link opens an HTML preview with the
executed cell outputs. Its **Download .ipynb** link retrieves the clean
notebook for Jupyter or Colab. Previewing HTML artifacts in a private GitLab
project requires GitLab Pages and Pages access control on the instance.

In GitLab, open **Build → Pipelines**, select the pipeline for your commit,
and open **test:notebooks:markdown → Job artifacts → Download**. Extract the
ZIP and open `lesson-artifacts/<module>/<lesson>/lesson.executed.ipynb` in
Jupyter to inspect the outputs. Open the sibling `lesson.ipynb` for a fresh run.
Keep the extracted folders together so script and lesson links resolve.

In Colab, open the clean notebook, select a GPU runtime, and uncomment and run
the setup cell. Like the Academic notebook template, it installs the packages
and downloads the public CUDA-Q Academic repository archive automatically. It
extracts this lesson’s scripts, figures, and supporting files. Restart the
session, then continue with the next cell. For a feature-branch lesson whose
files have yet to reach public `main`, use the extracted CI artifact in Jupyter
to test that branch’s exact scripts.

### Testing the Markdown lessons in CI

Commit the Markdown, scripts, figures, and catalog entry. On every created
pipeline, `build:notebooks:markdown` runs the converter unit tests and builds
all lessons marked `local_markdown`. The build job saves the clean notebooks
with their source files. The dependent GPU job `test:notebooks:markdown`
downloads that artifact, executes each notebook in its own folder and fresh
kernel, and saves the outputs. A second job, `test:scripts:markdown`, independently
runs each linked exercise from the same build. Both checks must pass.

To test a branch manually, use **Build → Pipelines → New pipeline** and select
the branch. The Markdown jobs require no pipeline variables. To enable the same
process on `main`, merge the tested CI configuration, converter, tests, catalog
and lesson sources through the repository's normal merge process. The project
needs a runner able to run the existing GPU notebook test environment. Verify
all three Markdown jobs on the resulting main-branch pipeline. A persistent public
**Open in Colab** link requires separately hosting the generated notebook.

To reproduce the jobs locally, use Python 3.11 or later for the tests and a
Jupyter kernel with CUDA-Q, CUDA-Q Algorithms, NumPy and PySCF for execution.
The Dynamics exercises require a GPU.

```bash
python -m pip install jupytext==1.19.8
python -m unittest discover -s utilities/tests -p 'test_lesson_to_notebook.py'
python utilities/lesson_to_notebook.py
python utilities/lesson_to_notebook.py --test-scripts
python utilities/lesson_to_notebook.py --execute-built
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
