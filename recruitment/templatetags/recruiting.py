from django import template

from ..engine import display

register = template.Library()
register.filter("skill", display)
