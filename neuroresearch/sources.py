"""PubMed and Europe PMC literature retrieval."""
import re
import xml.etree.ElementTree as ET
from datetime import date, timedelta

import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

PUBMED = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils"
EUROPE = "https://www.ebi.ac.uk/europepmc/webservices/rest"

TOPICS = {
    "Neurodegeneration": '("Alzheimer Disease"[MeSH Terms] OR Parkinson*[Title/Abstract] OR Huntington*[Title/Abstract] OR ALS[Title/Abstract])',
    "Epilepsy": '("Epilepsy"[MeSH Terms] OR seizure*[Title/Abstract] OR epileptogenesis[Title/Abstract])',
    "Stroke": '("Stroke"[MeSH Terms] OR ischemia[Title/Abstract] OR thrombectomy[Title/Abstract])',
    "Multiple Sclerosis": '("Multiple Sclerosis"[MeSH Terms] OR demyelination[Title/Abstract])',
    "Neuroimmunology": '(neuroimmunology[Title/Abstract] OR microglia[Title/Abstract] OR neuroinflammation[Title/Abstract])',
    "Neuro-oncology": '(glioma[Title/Abstract] OR glioblastoma[Title/Abstract] OR "brain tumor"[Title/Abstract])',
    "Neurogenetics": '(neurogenetic*[Title/Abstract] OR "genome-wide"[Title/Abstract] OR variant*[Title/Abstract])',
    "Neuropharmacology": '(neuropharmacology[Title/Abstract] OR neurotherapeutic*[Title/Abstract])',
    "Neuroimaging": '(neuroimaging[Title/Abstract] OR MRI[Title/Abstract] OR fMRI[Title/Abstract])',
    "Basic Neuroscience": '(synapse[Title/Abstract] OR neuronal[Title/Abstract] OR neuroplasticity[Title/Abstract] OR connectome[Title/Abstract])',
    "Clinical Neurology": '("Neurologic Manifestations"[MeSH Terms] OR neurology[Title/Abstract] OR neurological[Title/Abstract])',
}

EPMC_TERMS = {
    "Neurodegeneration": 'TITLE_ABS:Alzheimer OR TITLE_ABS:Parkinson OR TITLE_ABS:Huntington OR TITLE_ABS:ALS',
    "Epilepsy": 'TITLE_ABS:epilepsy OR TITLE_ABS:seizure OR TITLE_ABS:epileptogenesis',
    "Stroke": 'TITLE_ABS:stroke OR TITLE_ABS:ischemia OR TITLE_ABS:thrombectomy',
    "Multiple Sclerosis": 'TITLE_ABS:"multiple sclerosis" OR TITLE_ABS:demyelination',
    "Neuroimmunology": 'TITLE_ABS:neuroimmunology OR TITLE_ABS:microglia OR TITLE_ABS:neuroinflammation',
    "Neuro-oncology": 'TITLE_ABS:glioma OR TITLE_ABS:glioblastoma OR TITLE_ABS:"brain tumor"',
    "Neurogenetics": 'TITLE_ABS:neurogenetic OR TITLE_ABS:"genome-wide" OR TITLE_ABS:variant',
    "Neuropharmacology": 'TITLE_ABS:neuropharmacology OR TITLE_ABS:neurotherapeutic',
    "Neuroimaging": 'TITLE_ABS:neuroimaging OR TITLE_ABS:MRI OR TITLE_ABS:fMRI',
    "Basic Neuroscience": 'TITLE_ABS:synapse OR TITLE_ABS:neuronal OR TITLE_ABS:neuroplasticity OR TITLE_ABS:connectome',
    "Clinical Neurology": 'TITLE_ABS:neurology OR TITLE_ABS:neurological OR TITLE_ABS:neurologic',
}

SESSION = requests.Session()
retry = Retry(
    total=4,
    connect=4,
    read=4,
    backoff_factor=1.2,
    status_forcelist=(429, 500, 502, 503, 504),
    allowed_methods=frozenset(("GET",)),
    respect_retry_after_header=True,
)
SESSION.mount("https://", HTTPAdapter(max_retries=retry))
SESSION.headers.update({
    "User-Agent": "NeuroResearchAI/1.0 (academic literature discovery; contact: support@example.invalid)",
    "Accept": "application/json, application/xml, text/xml, */*",
})


def _clean(value):
    return re.sub(r"\s+", " ", value or "").strip()


def fetch_pubmed(days=7, limit=80, topics=None):
    topics = topics or list(TOPICS)
    terms = " OR ".join(f"({TOPICS[name]})" for name in topics if name in TOPICS)
    if not terms:
        terms = TOPICS["Clinical Neurology"]
    since = (date.today() - timedelta(days=days)).strftime("%Y/%m/%d")
    query = f'({terms}) AND ("{since}"[Date - Publication] : "3000"[Date - Publication])'
    response = SESSION.get(
        f"{PUBMED}/esearch.fcgi",
        params={"db": "pubmed", "term": query, "retmax": min(int(limit), 200), "retmode": "json", "sort": "date"},
        timeout=(15, 60),
    )
    response.raise_for_status()
    ids = response.json().get("esearchresult", {}).get("idlist", [])
    if not ids:
        return []
    details = SESSION.get(
        f"{PUBMED}/efetch.fcgi",
        params={"db": "pubmed", "id": ",".join(ids), "retmode": "xml"},
        timeout=(15, 90),
    )
    details.raise_for_status()
    root = ET.fromstring(details.text)
    output = []
    for article in root.findall(".//PubmedArticle"):
        pmid = _clean(article.findtext(".//PMID", default=""))
        title_node = article.find(".//ArticleTitle")
        title = _clean("".join(title_node.itertext())) if title_node is not None else ""
        abstract_parts = []
        for node in article.findall(".//Abstract/AbstractText"):
            label = _clean(node.attrib.get("Label", ""))
            value = _clean("".join(node.itertext()))
            if value:
                abstract_parts.append(f"{label}: {value}" if label else value)
        authors = []
        for author in article.findall(".//Author")[:6]:
            name = " ".join(filter(None, (author.findtext("ForeName"), author.findtext("LastName"))))
            if name:
                authors.append(name)
        journal = _clean(article.findtext(".//Journal/Title", default=""))
        pubdate = _clean(article.findtext(".//PubDate/Year") or article.findtext(".//PubDate/MedlineDate", default=""))
        doi = ""
        for article_id in article.findall(".//ArticleId"):
            if article_id.attrib.get("IdType") == "doi":
                doi = _clean(article_id.text or "")
                break
        if pmid:
            output.append({
                "pmid": pmid, "title": title, "authors": ", ".join(authors),
                "journal": journal, "pubdate": pubdate, "doi": doi,
                "abstract": "\n".join(abstract_parts), "source": "PubMed",
                "url": f"https://pubmed.ncbi.nlm.nih.gov/{pmid}/",
            })
    return output


def fetch_europepmc(days=7, limit=50, topics=None):
    topics = topics or list(TOPICS)
    clauses = [f"({EPMC_TERMS[name]})" for name in topics if name in EPMC_TERMS]
    query = " OR ".join(clauses) if clauses else EPMC_TERMS["Clinical Neurology"]
    start = (date.today() - timedelta(days=days)).isoformat()
    params = {
        "query": f"({query}) AND FIRST_PDATE:[{start} TO *]",
        "format": "json", "pageSize": min(max(int(limit), 1), 100),
        "sort": "FIRST_PDATE_D",
    }
    response = SESSION.get(f"{EUROPE}/search", params=params, timeout=(15, 60))
    response.raise_for_status()
    payload = response.json()
    output = []
    for item in payload.get("resultList", {}).get("result", []):
        pmid = _clean(item.get("pmid", ""))
        if not pmid:
            continue
        output.append({
            "pmid": pmid,
            "title": _clean(item.get("title", "")),
            "authors": _clean(item.get("authorString", "")),
            "journal": _clean(item.get("journalTitle", "")),
            "pubdate": _clean(item.get("firstPublicationDate", "")),
            "doi": _clean(item.get("doi", "")),
            "abstract": _clean(item.get("abstractText", "")),
            "source": "Europe PMC",
            "url": f"https://pubmed.ncbi.nlm.nih.gov/{pmid}/",
        })
    return output
