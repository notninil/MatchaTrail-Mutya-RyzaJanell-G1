from django.core.paginator import Page, Paginator
from django.utils.functional import cached_property


class SpreadPaginator(Paginator):
    """Paginate a collection whose first spread has room for fewer records."""

    def __init__(self, object_list, per_page, first_size):
        super().__init__(object_list, per_page)
        self.first_size = first_size

    @cached_property
    def num_pages(self):
        remaining = max(0, self.count - self.first_size)
        return 1 + (remaining + self.per_page - 1) // self.per_page

    def offset(self, number):
        return 0 if number == 1 else self.first_size + (number - 2) * self.per_page

    def number_for_index(self, index):
        """Return the spread containing a zero-based position in the collection."""
        return 1 if index < self.first_size else 2 + (index - self.first_size) // self.per_page

    def page(self, number):
        number = self.validate_number(number)
        start = self.offset(number)
        size = self.first_size if number == 1 else self.per_page
        return SpreadPage(self.object_list[start:start + size], number, self)


class SpreadPage(Page):
    def start_index(self):
        return self.paginator.offset(self.number) + 1 if self.paginator.count else 0

    def end_index(self):
        return self.paginator.offset(self.number) + len(self)
