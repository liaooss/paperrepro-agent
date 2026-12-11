"""Conservative adapter for natural-language processing experiments."""

from __future__ import annotations

from ..models import PaperDoc, RepoScan
from .base import DomainAdapter, ExperimentProfile


class NLPAdapter(DomainAdapter):
    name = "nlp"
    DEFAULT_TASK = "text_classification"

    # Bare "transformer" is deliberately absent: CV and time-series papers use
    # it too. Only language-specific spellings count as evidence here.
    DOMAIN_CUES = (
        "natural language processing",
        "nlp",
        "language model",
        "language modeling",
        "text classification",
        "sentiment analysis",
        "machine translation",
        "question answering",
        "named entity recognition",
        "tokenization",
        "bert",
        "gpt",
        "t5",
        "glue",
        "sst-2",
        "squad",
        "wmt14",
        "bleu",
        "rouge",
        "perplexity",
        "exact match",
    )
    DEPENDENCY_CUES = (
        "transformers",
        "nltk",
        "spacy",
        "tokenizers",
        "sentencepiece",
        "huggingface",
    )
    PATH_CUES = (
        "nlp/",
        "/nlp/",
        "text/",
        "token",
        "lm/",
        "bert/",
        "translation/",
        "qa/",
    )
    TASK_RULES = (
        (
            "question_answering",
            ("question answering", "squad", "exact match"),
        ),
        (
            "machine_translation",
            ("machine translation", "bleu", "wmt14", "wmt16", "iwslt"),
        ),
        (
            "language_modeling",
            ("language model", "language modeling", "perplexity", "gpt"),
        ),
        ("text_classification", ("text classification", "sentiment", "sst-2", "glue")),
    )

    def identify(self, doc: PaperDoc, scan: RepoScan) -> ExperimentProfile:
        return self._identify(doc, scan)
