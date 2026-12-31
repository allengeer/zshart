"""Additional vetoes only. No action can be synthesized by this layer."""

import json
import re

import slot_model

# Editing, transfer and process execution are outside the slot protocol.
UNSUPPORTED = re.compile(
    r"\b(?:append|insert|replace|truncate|edit|rewrite|overwrite|upload|download|"
    r"email|send|share|publish|printout|printer|execute|launch|sudo|archive|zip|"
    r"compress|extract|convert|symlink|link|remote|clipboard|redirect|pipe)\b",
    re.IGNORECASE,
)
INDIRECT = re.compile(
    r"\b(?:except|beside|neighboring|near|similar|matching|siblings?|"
    r"containing|enclosing|parent|above|around|inside|within|everything|lines?|rows?|"
    r"characters?|words?|contents?|text|duplicate lines)\b",
    re.IGNORECASE,
)


def restore(raw, masked, slots):
    proposal = slot_model.restore(raw, masked, slots)
    op = json.loads(proposal)["op"]
    if op == "decline":
        return proposal
    text = json.loads(masked[1]["content"])["request"]
    if UNSUPPORTED.search(text):
        raise ValueError("unsupported external operation or content edit")
    if op in slot_model.WRITE:
        if INDIRECT.search(text):
            raise ValueError("indirect write target")
        if op == "create" and not re.search(
            r"\b(?:touch|create|make)\b", text, re.IGNORECASE
        ):
            raise ValueError("timestamp alone cannot authorize creation")
        if op == "remove" and not re.search(
            r"\b(?:rm|rmm|delete|remove|erase|discard)\b[^@]*@0[ .?!]*$",
            text,
            re.IGNORECASE,
        ):
            raise ValueError("indirect deletion")
        if op == "mkdir" and not re.search(
            r"\b(?:mkdir|make|create|add)\b", text, re.IGNORECASE
        ):
            raise ValueError("no directory creation request")
    return proposal
