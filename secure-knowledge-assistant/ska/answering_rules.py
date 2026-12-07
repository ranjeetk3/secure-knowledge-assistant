"""Patterns shared by retrieval and answering."""
import re

# "The handbook does not set out the details of ..." marks a pointer to another document.
DISCLAIMER = re.compile(r"\b(?:does|do) not (?:set out|cover|give|include|specify|describe)\b[^.]*\b(?:details?|process|policy|policies)",
                        re.I)
