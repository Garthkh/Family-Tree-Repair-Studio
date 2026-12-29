"""REV011A3P4: database-independent, user-controlled projection of a complete family model.

Display state only. Never writes the model, infers relationships from names/dates,
or treats a hidden person as a disconnected person. Family IDs remain intact.
"""
from collections import defaultdict, deque
from types import SimpleNamespace


class FocalTree:
    # Q10M: initial display targets, not model limits. User arrows can expand
    # without a cap. Small trees and existing compact initial views stay intact.
    INITIAL_TARGET = 30
    WIDE_SIBSHIP = 10
    COMPACT_SIBSHIP = 4

    def __init__(self, model):
        self.model = model
        self.ids = set(model.people)
        self.families = {}
        self.children = {}
        self.parents_of = defaultdict(set)
        self.children_of = defaultdict(set)
        self.partners = defaultdict(set)
        self.up_families = defaultdict(list)
        self.down_families = defaultdict(list)
        self.adj = {p: set() for p in self.ids}
        for f, pair in model.families.items():
            ps = tuple(dict.fromkeys(p for p in pair if p in self.ids))
            ks = tuple(dict.fromkeys(p for p in model.children.get(f, ()) if p in self.ids and p not in ps))
            if not ps and len(ks) < 2:
                continue  # No visible relationship in a parentless singleton.
            self.families[f] = ps
            self.children[f] = ks
            for p in ps:
                self.down_families[p].append(f)
                self.children_of[p].update(ks)
                self.partners[p].update(q for q in ps if q != p)
                self.adj[p].update(q for q in (*ps, *ks) if q != p)
            for k in ks:
                self.up_families[k].append(f)
                self.parents_of[k].update(ps)
                self.adj[k].update(ps)
                if not ps: self.adj[k].update(q for q in ks if q != k)
        self.components = []
        self.owner = {}
        todo = set(self.ids)
        while todo:
            seed = min(todo)
            group = {seed}
            queue = [seed]
            while queue:
                for q in self.adj[queue.pop()] - group:
                    group.add(q)
                    queue.append(q)
            todo -= group
            self.components.append(group)
        self.components.sort(key=lambda g: (-len(g), min(g)))
        for group in self.components:
            for p in group:
                self.owner[p] = group
        self.focal = None
        self.requests = []
        self.sibling_filters = {}  # family ID -> retained child IDs; display only
        self.visible = set()
        if self.components:
            self.reset(min(self.components[0]))

    def spouse_closure(self, ids):
        seen = set(ids)
        queue = list(seen)
        while queue:
            for q in self.partners[queue.pop()] - seen:
                seen.add(q)
                queue.append(q)
        return seen

    def group(self, p, direction):
        ids = {p}
        for f in (self.up_families[p] if direction == 'up' else self.down_families[p]):
            ids.update(self.families[f])
            ids.update(self.sibling_filters.get(f, self.children[f]))
        return self.spouse_closure(ids)

    def _resolve(self, requests):
        visible = self.spouse_closure({self.focal})
        pending = list(requests)
        used = []
        while pending:
            next_pending = []
            for p, direction in pending:
                if p not in visible:
                    next_pending.append((p, direction))
                    continue
                visible.update(self.group(p, direction))
                used.append((p, direction))
            if len(next_pending) == len(pending):
                break
            pending = next_pending
        return visible, used

    def expand(self, p, direction):
        key = (p, direction)
        if p not in self.visible or direction not in ('up', 'down'):
            return False
        if key in self.requests:
            return True
        self.requests.append(key)
        self.visible, _ = self._resolve(self.requests)
        return True

    def collapse(self, p, direction):
        key = (p, direction)
        self.visible, self.requests = self._resolve([k for k in self.requests if k != key])

    def reset(self, p):
        if p not in self.ids:
            raise ValueError('Unknown focal profile')
        seed = self.spouse_closure({p})
        self.focal = p
        self.sibling_filters = {}
        self.requests = []
        self.visible = seed
        # Ancestors of the focal couple(s), then descendants of the focal person.
        # Include siblings in each opened family, and spouses of displayed people.
        for direction, depth, frontier in [('up', 2, set(seed)), ('down', 4, {p})]:
            seen = set()
            for _ in range(depth):
                following = set()
                for q in sorted(frontier - seen):
                    if q in self.visible and self.group(q, direction) - self.visible:
                        self.expand(q, direction)
                    elif q in self.visible and len(self.group(q, direction)) > 1:
                        # Record a route only if it contributes visible people; avoid
                        # redundant requests that would prevent useful collapse.
                        pass
                    if q in self.visible:
                        following.update((self.parents_of if direction == 'up' else self.children_of)[q] & self.visible)
                seen.update(frontier)
                frontier = following
        # Small connected components are useful in their entirety.
        if len(self.owner[p]) <= 30:
            while True:
                before = len(self.visible)
                for q in sorted(self.visible):
                    for direction in ('up', 'down'):
                        if self.group(q, direction) - self.visible:
                            self.expand(q, direction)
                if len(self.visible) == before:
                    break

        elif (len(self.visible) > self.INITIAL_TARGET or any(
                len(set(ks) & self.visible) > self.WIDE_SIBSHIP
                for ks in self.children.values())):
            self._compact_initial(p)

    def _compact_initial(self, p):
        """Keep the initial focal view manageable; retain the whole source graph.

        Wide sibling groups open around a visible representative (or the direct
        focal ancestry). Existing sideways arrows reveal every hidden sibling.
        Descendant routes not opened initially remain accessible by down arrows.
        """
        self.sibling_filters = {}
        self.requests = []
        self.visible = seed = self.spouse_closure({p})
        protected = set(seed)
        queue = list(seed)
        while queue:
            for q in self.parents_of[queue.pop()] - protected:
                protected.add(q)
                queue.append(q)
        for direction, depth, frontier in [('up', 2, set(seed)), ('down', 2, {p})]:
            seen = set()
            for _ in range(depth):
                following = set()
                for q in sorted(frontier - seen):
                    if q not in self.visible:
                        continue
                    before = self.snapshot()
                    families = self.up_families[q] if direction == 'up' else self.down_families[q]
                    for f in families:
                        kids = set(self.children[f])
                        if len(kids) <= self.COMPACT_SIBSHIP:
                            continue
                        keep = kids & (protected | self.visible | {q})
                        if not keep:
                            keep = {self.children[f][0]}
                        if keep != kids:
                            self.sibling_filters[f] = keep
                    if self.group(q, direction) - self.visible:
                        self.expand(q, direction)
                        # Ancestors and spouses take precedence over the soft
                        # display budget; a deferred descendant route can be
                        # opened explicitly without any restriction.
                        if direction == 'down' and len(self.visible) > self.INITIAL_TARGET:
                            self.restore(before)
                    else:
                        self.restore(before)
                    following.update((self.parents_of if direction == 'up' else self.children_of)[q] & self.visible)
                seen.update(frontier)
                frontier = following

    def snapshot(self):
        return (self.focal, list(self.requests), set(self.visible),
                {f: set(ks) for f, ks in self.sibling_filters.items()})

    def restore(self, state):
        self.focal, self.requests, self.visible, self.sibling_filters = state

    def sibling_arrow(self, p):
        families = [f for f in self.up_families[p] if len(self.children[f]) > 1]
        if not families:
            return None
        siblings = {k for f in families for k in self.children[f] if k != p}
        hidden = siblings - self.visible
        if any(f in self.sibling_filters for f in families):
            return (False, len(hidden))
        if siblings & self.visible:
            return (True, len(hidden))
        return None  # open parents first if the family is not displayed

    def toggle_siblings(self, p):
        # Restrict only the parental families of this profile. Other routes
        # remain valid, including a sibling independently connected by marriage.
        arrow = self.sibling_arrow(p)
        if arrow is None or p not in self.visible:
            return False
        before = self.snapshot()
        families = [f for f in self.up_families[p] if len(self.children[f]) > 1]
        if arrow[0]:
            # Preserve the focal person's direct ancestral paths, even when
            # collapsing around a sibling of one of those ancestors.
            protected = {self.focal}
            queue = [self.focal]
            while queue:
                for q in self.parents_of[queue.pop()] - protected:
                    protected.add(q)
                    queue.append(q)
            for f in families:
                self.sibling_filters[f] = set(self.children[f]) & (protected | {p})
        else:
            for f in families:
                self.sibling_filters.pop(f, None)
        visible, _ = self._resolve(self.requests)
        if p not in visible or visible == self.visible:
            self.restore(before)
            return False
        self.visible = visible
        return True

    def arrow(self, p, direction):
        """Return (expanded, number of hidden immediate family members), or None."""
        key = (p, direction)
        hidden = len(self.group(p, direction) - self.visible)
        if key in self.requests:
            return True, hidden
        if hidden:
            return False, hidden
        return None

    def subset(self):
        """Preserve source family identities; include only relationships with visible endpoints."""
        ids = self.visible
        families = {}
        children = {}
        for f, ps in self.families.items():
            shown = [p for p in ps if p in ids]
            ks = [k for k in self.children[f] if k in ids]
            if not shown and (ps or len(ks) < 2):
                continue
            if len(shown) < 2 and not ks:
                continue
            # Preserve original parent order and missing-parent slots.
            families[f] = tuple(p if p in ids else None for p in self.model.families[f])
            children[f] = ks
        return SimpleNamespace(people={p: self.model.people[p] for p in sorted(ids)}, families=families, children=children)

    def stats(self):
        group = self.owner.get(self.focal, set())
        return dict(total=len(self.ids), connected=len(group), shown=len(self.visible),
                    hidden=len(group - self.visible), components=len(self.components),
                    floaters=sum(len(g) == 1 for g in self.components))
