# Contribution guidelines

Contributing to this project should be as easy and transparent as possible, whether it's:

- Reporting a bug
- Discussing the current state of the code
- Submitting a fix
- Proposing new features

## GitHub is used for everything

GitHub is used to host code, track issues and feature requests, and accept pull requests.

Pull requests are the best way to propose changes to the codebase.

1. Fork the repo and create your branch from `main`.
2. If you've changed something, update the documentation.
3. Format and lint the Python code with Black and Ruff.
4. Run the test suite.
5. Issue that pull request!

## Any contributions you make will be under the MIT Software License

In short, when you submit code changes, your submissions are understood to be under the same [MIT License](http://choosealicense.com/licenses/mit/) that covers the project. Feel free to contact the maintainers if that's a concern.

## Report bugs using GitHub's [issues](../../issues)

GitHub issues are used to track public bugs.
Report a bug by [opening a new issue](../../issues/new/choose); it's that easy!

## Write bug reports with detail, background, and sample code

**Great Bug Reports** tend to have:

- A quick summary and/or background
- Steps to reproduce
  - Be specific!
  - Give sample code if you can.
- What you expected would happen
- What actually happens
- Notes (possibly including why you think this might be happening, or stuff you tried that didn't work)

People *love* thorough bug reports. I'm not even kidding.

## Use a consistent coding style

Use [Black](https://black.readthedocs.io/) and [Ruff](https://docs.astral.sh/ruff/):

```shell
black --check custom_components/pacific_power tests
ruff check custom_components/pacific_power tests
```

## Test your code modification

For the full test suite, use Python 3.14.2 or newer in the 3.14 series and
install the development dependencies in a virtual environment. The Recorder
test starts temporary Home Assistant and SQLite instances and mocks the
Pacific Power API; no utility account is needed. Without Home Assistant, the
standard-library client tests still run and the Recorder test is skipped.

```shell
python3 -m pip install -r requirements_dev
```

Run the tests before opening a pull request:

```shell
python3 -m unittest discover -s tests -v
```

When changing Home Assistant-specific setup, entity, or recorder behavior, also
test the custom component in a development Home Assistant instance.

## License

By contributing, you agree that your contributions will be licensed under its MIT License.
