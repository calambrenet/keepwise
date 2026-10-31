{% autoescape off %}# Project context

## Project

- Client: {{ client.name }}
- Client description: {{ client.description }}
- Project: {{ project.name }}
- Identifier: {{ project.full_slug }}
- Description: {{ project.description }}
- Stack: {{ project.stack }}

## Company rules
{% for rule in company_rules %}
### {{ rule.title }}

{{ rule.content }}
{% endfor %}

## Client rules
{% for rule in client_rules %}
### {{ rule.title }}

{{ rule.content }}
{% endfor %}

## Project rules
{% for rule in project_rules %}
### {{ rule.title }}

{{ rule.content }}
{% endfor %}

## Decisions in force
{% for decision in decisions %}
### {{ decision.text }}
{% if decision.reason %}
Reason: {{ decision.reason }}
{% endif %}
{% endfor %}{% endautoescape %}
