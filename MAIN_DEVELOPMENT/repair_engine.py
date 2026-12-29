"""REV005B — Common in-memory genealogy repair engine.

No native database writing is performed by this module.
"""

from copy import deepcopy


class RepairError(ValueError):
    pass


class RepairEngine:

    FIELDS = (
        'people',
        'names',
        'name_parts',
        'sort_keys',
        'families',
        'children',
    )

    def __init__(self, model):
        self.model = model
        self.history = []

    def snapshot(self):
        return {
            field: deepcopy(getattr(self.model, field, {}))
            for field in self.FIELDS + ('profile_places', 'transferred_records')
        }

    def restore(self, snapshot):
        for field in self.FIELDS + ('profile_places', 'transferred_records'):
            setattr(self.model, field, deepcopy(snapshot.get(field, {})))

    def integrity_errors(self):
        m = self.model
        errors = set()

        for family, parents in m.families.items():
            for person in parents:
                if person and person not in m.people:
                    errors.add(
                        ('missing parent', family, person)
                    )

        for family, children in m.children.items():
            if family not in m.families:
                errors.add(('missing family', family))

            seen = set()

            for person in children:
                if person not in m.people:
                    errors.add(
                        ('missing child', family, person)
                    )

                if person in seen:
                    errors.add(
                        ('duplicate child', family, person)
                    )

                seen.add(person)

        return errors

    def descendants(self, person):
        found = set()
        pending = [person]

        while pending:
            current = pending.pop()

            if current in found:
                continue

            found.add(current)

            for family in self.model.own_families(current):
                pending.extend(
                    self.model.children.get(family, [])
                )

        return found

    def connections(self, person):
        if person not in self.model.people:
            raise RepairError('Person no longer exists.')

        return {
            'parental': self.model.parent_families(person),
            'partner': self.model.own_families(person),
        }

    def commit(self, before, previous_errors, description):
        new_errors = self.integrity_errors() - previous_errors

        if new_errors:
            self.restore(before)
            raise RepairError(
                'Repair rejected: new structural errors.'
            )

        self.history.append((description, before))
        return description

    def check_move(self, person, branch=False):
        mode = self.deletion_mode(person)
        if mode == "restricted":
            raise RepairError(
                "This person has dependent children.\n\n"
                "Edit this relationship in your main family tree application.\n\n"
                "Alternatively, select the husband to move his entire "
                "descending branch, including spouses and descendants.\n\n"
                "No changes have been made."
            )
        if branch:
            if mode != "branch":
                raise RepairError("Select a husband with a family for Move branch.")
        elif mode == "branch":
            raise RepairError("This person has a family.\n\nUse Move branch.\n\nNo changes have been made.")
        elif self.model.own_families(person):
            raise RepairError("This person has a partner or family connection.\n\nEdit this relationship in your main family tree application.\n\nNo changes have been made.")

    def move_individual(self, person, source, destination):
        return self._move(person, source, destination, False)

    def move_branch(self, person, source, destination):
        return self._move(person, source, destination, True)

    def _move(self, person, source, destination, branch):
        self.check_move(person, branch)
        m = self.model

        if person not in m.people:
            raise RepairError('Invalid individual.')

        if destination not in m.families:
            raise RepairError('Invalid destination family.')

        if source == destination:
            raise RepairError(
                'Source and destination are identical.'
            )

        if source is not None:
            if source not in m.families:
                raise RepairError('Invalid source family.')

            if m.children.get(source, []).count(person) != 1:
                raise RepairError(
                    'Source connection is missing or duplicated.'
                )

        if person in m.children.get(destination, []):
            raise RepairError(
                'Person already belongs to destination family.'
            )

        parents = m.families[destination]

        if not any(parents):
            raise RepairError(
                'Destination has no recorded parents.'
            )

        descendants = self.descendants(person)
        if branch:
            people, _ = self.branch_plan(person, source)
            if any(p in people for p in parents if p):
                raise RepairError('Destination parent belongs to the selected branch.')
        if source is None and m.parent_families(person):
            raise RepairError('Choose an existing source parental connection.')

        for parent in parents:
            if parent and parent not in m.people:
                raise RepairError(
                    'Destination contains an invalid parent.'
                )

            if parent and parent in descendants:
                raise RepairError(
                    'Move would create an ancestry cycle.'
                )

        before = self.snapshot()
        previous_errors = self.integrity_errors()

        try:
            if source is not None:
                m.children[source].remove(person)

            m.children.setdefault(destination, []).append(person)

            if m.people != before['people']:
                raise RepairError(
                    'Unexpected change to personal records.'
                )

            return self.commit(
                before,
                previous_errors,
                f'Moved {"branch" if branch else "individual"} ID {person} to family '
                f'#{destination}'
            )

        except Exception:
            self.restore(before)
            raise

    def deletion_mode(self, person):
        m = self.model

        if person not in m.people:
            raise RepairError("Invalid individual.")

        families = m.own_families(person)

        father_role = any(
            m.families[f][0] == person
            for f in families
        )

        mother_with_children = any(
            m.families[f][1] == person
            and m.children.get(f)
            for f in families
        )

        if mother_with_children:
            return "restricted"

        if father_role and any(
            m.children.get(f)
            or any(q and q != person for q in m.families[f])
            for f in families
        ):
            return "branch"

        if any(m.children.get(f) for f in families):
            return "restricted"

        return "individual"

    def check_individual_deletion(self, person):
        mode = self.deletion_mode(person)

        if mode == "restricted":
            raise RepairError(
                "This person has dependent children.\n\n"
                "Edit this relationship in your main family "
                "tree application.\n\n"
                "Alternatively, select the husband to delete "
                "his entire descending branch, including "
                "spouses and descendants.\n\n"
                "No changes have been made."
            )

        if mode == "branch":
            raise RepairError(
                "This person has a family.\n\n"
                "Use Delete branch to review the entire "
                "descending branch, including spouses.\n\n"
                "No changes have been made."
            )

    def branch_plan(self, person, family=None):
        from branch_selection import inspect_branch

        if person not in self.model.people:
            raise RepairError("Invalid branch root.")

        if self.deletion_mode(person) == "restricted":
            self.check_individual_deletion(person)

        people, warnings = inspect_branch(
            self.model, family, person
        )

        if not people.issubset(self.model.people):
            raise RepairError(
                "Branch contains invalid person references."
            )

        return people, warnings

    def delete_branch(self, person, family, approved_people):
        m = self.model
        people, warnings = self.branch_plan(person, family)

        if people != set(approved_people):
            raise RepairError(
                "Branch selection has changed. Review again."
            )

        return self._delete_people(people, f"branch ID {person}")

    def junction_plan(self, family):
        from branch_selection import inspect_junction
        try:
            return inspect_junction(self.model, family)
        except ValueError as exc:
            raise RepairError(str(exc)) from exc

    def repair_junction(self, source, destination, approved_roots, approved_people, approved_warnings):
        roots, people, warnings = self.junction_plan(source)
        if roots != tuple(approved_roots) or people != set(approved_people) or warnings != list(approved_warnings):
            raise RepairError('Selection changed; review again.')
        if destination is None:
            return self._delete_people(people, f'family #{source} junction')
        m = self.model
        if destination == source or destination not in m.families:
            raise RepairError('Invalid or identical destination family.')
        parents = {p for p in m.families[destination] if p}
        if not parents or not parents.issubset(m.people) or parents & people:
            raise RepairError('Invalid destination parents or destination within selected branches.')
        if set(roots).intersection(m.children.get(destination, [])):
            raise RepairError('A selected child already belongs to the destination.')
        before = self.snapshot()
        previous_errors = self.integrity_errors()
        try:
            m.children[source] = []
            m.children.setdefault(destination, []).extend(roots)
            for field in self.FIELDS:
                if field != 'children' and getattr(m, field) != before[field]:
                    raise RepairError('Unexpected change to preserved records.')
            return self.commit(before, previous_errors, f'Moved {len(roots)} branches from family #{source} to #{destination}')
        except Exception:
            self.restore(before)
            raise

    def _delete_people(self, people, description):
        m = self.model
        before = self.snapshot()
        previous_errors = self.integrity_errors()

        try:
            for f, children in list(m.children.items()):
                m.children[f] = [
                    p for p in children if p not in people
                ]

            for f, parents in list(m.families.items()):
                m.families[f] = tuple(
                    0 if p in people else p for p in parents
                )

                if (
                    not any(m.families[f])
                    and not m.children.get(f)
                ):
                    old_parents = before["families"][f]
                    old_children = before["children"].get(f, [])

                    if people.intersection(
                        set(old_parents) | set(old_children)
                    ):
                        m.families.pop(f)
                        m.children.pop(f, None)

            for field in (
                "people", "names",
                "name_parts", "sort_keys"
            ):
                for p in people:
                    getattr(m, field).pop(p, None)

            if set(m.people) != set(before["people"]) - people:
                raise RepairError(
                    "Unexpected change to deletion scope."
                )

            return self.commit(
                before, previous_errors,
                f"Deleted {description}: "
                f"{len(people)} individuals"
            )

        except Exception:
            self.restore(before)
            raise

    def delete_individual(self, person):
        self.check_individual_deletion(person)
        m = self.model

        if person not in m.people:
            raise RepairError('Invalid individual.')

        before = self.snapshot()
        previous_errors = self.integrity_errors()

        try:
            for family, children in m.children.items():
                m.children[family] = [
                    child for child in children
                    if child != person
                ]

            for family, parents in m.families.items():
                m.families[family] = tuple(
                    0 if parent == person else parent
                    for parent in parents
                )

            for field in (
                'people', 'names',
                'name_parts', 'sort_keys'
            ):
                getattr(m, field).pop(person, None)

            expected = set(before['people']) - {person}

            if set(m.people) != expected:
                raise RepairError(
                    'Unexpected deletion of other individuals.'
                )

            return self.commit(
                before,
                previous_errors,
                f'Deleted individual ID {person}'
            )

        except Exception:
            self.restore(before)
            raise

    def undo(self):
        if not self.history:
            raise RepairError('No repair to undo.')

        description, snapshot = self.history[-1]
        self.restore(snapshot)
        self.history.pop()

        return f'Undone: {description}'
