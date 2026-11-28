"""The content add-on of the engine: components that reach published text and deliver documents.

Like ``workflow_engine_providers``, this package ships in the engine's wheel but is not part of the
core: nothing in the core imports it, and an installation loads it by naming it in the
``external_modules`` list of the engine configuration file (ADR 005). See ADR 023 §1.

Importing this package registers the components written on the standard library: fetching a page,
taking the text out of an HTML page, and reading a page by its sections - its numbered outline and
the text of the sections chosen from it. The PDF components live in the submodule
``workflow_engine_content.pdf``, named separately, because their library is the optional ``pdf``
extra of the distribution (ADR 023 §2).
"""

from workflow_engine_content import fetch, html_sections, html_text
