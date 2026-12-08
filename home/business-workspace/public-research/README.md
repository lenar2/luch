# LUCH public research workbench

F220 source portion for one specific research vertical: manual lookup of
official aggregate World Development Indicators, with exact source URLs,
annual observations, retrieval time and source update date.

Open the separate interactive workbench from the repository root:

```
python3 -B home/business-workspace/public-research/market_indicator_lookup.py
```

Select one displayed economic indicator, an explicit country code and an
ordered annual period. The program performs only the two fixed World Bank
data/metadata GETs. It does not retrieve any target supplied as a URL, use
credentials, access a signed-in account, collect contacts or enter an agent
registry. The offline office workbench remains unchanged in its network
boundary. The provider's actual source notes and organization are retained;
missing values are not interpreted as zero.

Official references:

- [World Bank Indicators API](https://datahelpdesk.worldbank.org/knowledgebase/articles/889392-about-the-indicators-api-documentation)
- [API query structure and date ranges](https://datahelpdesk.worldbank.org/knowledgebase/articles/898581-api-basic-call-structures)
- [Indicator metadata](https://datahelpdesk.worldbank.org/knowledgebase/articles/898599-indicator-api-queries)

Source-only contribution. Network execution, response handling against the
live API and any integration into a released product have not been tested or
activated in this session. This is not a general Internet search engine.
