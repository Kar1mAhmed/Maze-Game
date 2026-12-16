"""Interactive widgets: animated buttons, keyboard-navigable button lists and steppers."""

from __future__ import annotations

from collections.abc import Callable, Sequence

import pygame

from maze_rescue.ui import theme

HOVER_SPEED = 10.0  # 1 / seconds for the hover animation to complete
PRESS_TIME = 0.12


class _Clock:
    """Per-widget frame timer so widgets animate without being handed ``dt``."""

    def __init__(self) -> None:
        self._last = pygame.time.get_ticks()

    def tick(self) -> float:
        now = pygame.time.get_ticks()
        dt, self._last = (now - self._last) / 1000.0, now
        return min(max(dt, 0.0), 0.1)


class Button:
    """A rounded panel button with hover, focus and press animation.

    ``on_click`` receives the mouse button number (1 = left, 3 = right; keyboard
    activation passes 1). ``size`` is the font size, ``hover`` the accent colour
    the button glows with when hovered or focused. A ``primary`` button is
    filled with its ``hover`` colour even at rest: use it for the one main
    action of a screen.
    """

    def __init__(
        self,
        text: str,
        center: tuple[int, int],
        on_click: Callable[[int], None],
        *,
        size: int = 48,
        color: tuple[int, int, int] = theme.TEXT,
        hover: tuple[int, int, int] = theme.ACCENT,
        image: pygame.Surface | None = None,
        width: int | None = None,
        icon: Callable[[pygame.Surface, pygame.Rect, tuple[int, int, int]], None] | None = None,
        primary: bool = False,
    ) -> None:
        self.text = text
        self.center = center
        self.on_click = on_click
        self.size = size
        self.color = color
        self.hover = hover
        self.image = image
        self.width = width
        self.icon = icon
        self.primary = primary
        self.hovered = False
        self.focused = False
        self._glow = 0.0  # 0..1 animated hover/focus amount
        self._press = 0.0  # seconds of press flash left
        self._clock = _Clock()

    @property
    def rect(self) -> pygame.Rect:
        if self.image is not None:
            return self.image.get_rect(center=self.center)
        tw, th = theme.text_size(self.text, self.size)
        pad_x, pad_y = max(16, self.size // 2), max(8, self.size // 4)
        w = max(self.width or 0, tw + 2 * pad_x)
        return pygame.Rect(0, 0, w, th + 2 * pad_y).move(self.center[0] - w // 2, self.center[1] - th // 2 - pad_y)

    @property
    def active(self) -> bool:
        return self.hovered or self.focused

    def click(self, button: int = 1) -> None:
        self._press = PRESS_TIME
        self.on_click(button)

    def handle_event(self, event: pygame.event.Event) -> bool:
        if event.type == pygame.MOUSEMOTION:
            self.hovered = self.rect.collidepoint(event.pos)
        elif event.type == pygame.MOUSEBUTTONDOWN and event.button in (1, 3) and self.rect.collidepoint(event.pos):
            self.click(event.button)
            return True
        return False

    def draw(self, surface: pygame.Surface) -> None:
        dt = self._clock.tick()
        target = 1.0 if self.active else 0.0
        step = HOVER_SPEED * dt
        self._glow = min(target, self._glow + step) if target > self._glow else max(target, self._glow - step)
        self._press = max(0.0, self._press - dt)

        if self.image is not None:
            surface.blit(self.image, self.image.get_rect(center=self.center))
            color = theme.mix(self.color, self.hover, self._glow)
            theme.draw_text(surface, self.text, self.size, color, center=self.center)
            return

        g = theme.ease_out(self._glow)
        rect = self.rect.move(0, -round(2 * g))
        if self._press > 0:
            rect = rect.inflate(-6, -4).move(0, 2)
        radius = min(theme.RADIUS, rect.h // 2)
        shadow = rect.move(0, 4)
        pygame.draw.rect(surface, theme.INK, shadow, border_radius=radius)
        if self.primary:
            self._draw_primary(surface, rect, radius, g)
            return
        fill = theme.mix(theme.PANEL_LIGHT, theme.mix(theme.PANEL_LIGHT, self.hover, 0.45), g)
        if self._press > 0:
            fill = theme.mix(fill, self.hover, 0.4)
        pygame.draw.rect(surface, fill, rect, border_radius=radius)
        border = theme.mix(theme.PANEL_BORDER, self.hover, g)
        pygame.draw.rect(surface, border, rect, width=2, border_radius=radius)
        if g > 0.01:  # accent bar on the left edge slides in on hover
            bar = pygame.Rect(rect.left + 8, rect.top + 10, 4, max(0, rect.h - 20))
            bar.h = round(bar.h * g)
            bar.centery = rect.centery
            pygame.draw.rect(surface, self.hover, bar, border_radius=2)
        text_color = theme.mix(theme.mix(self.color, theme.MUTED, 0.15), self.color, g)
        if self.icon is not None:
            self.icon(surface, rect, text_color)
        theme.draw_text(surface, self.text, self.size, text_color, center=rect.center)

    def _draw_primary(self, surface: pygame.Surface, rect: pygame.Rect, radius: int, g: float) -> None:
        fill = theme.mix(theme.mix(self.hover, theme.INK, 0.22), theme.mix(self.hover, (255, 255, 255), 0.08), g)
        if self._press > 0:
            fill = theme.mix(fill, (255, 255, 255), 0.2)
        pygame.draw.rect(surface, fill, rect, border_radius=radius)
        # Lighter top half gives the button a little volume.
        top = pygame.Rect(rect.left + 3, rect.top + 3, rect.w - 6, rect.h // 2 - 3)
        pygame.draw.rect(surface, theme.mix(fill, (255, 255, 255), 0.1), top, border_radius=max(2, radius - 3))
        border = theme.mix(theme.mix(self.hover, (255, 255, 255), 0.15), (255, 255, 255), 0.55 * g)
        pygame.draw.rect(surface, border, rect, width=2, border_radius=radius)
        if self.icon is not None:
            self.icon(surface, rect, self.color)
        theme.draw_text(surface, self.text, self.size, self.color, shadow=True, center=rect.center)


def play_icon(surface: pygame.Surface, rect: pygame.Rect, color: tuple[int, int, int]) -> None:
    """Button icon: a "play" triangle near the left edge."""
    theme.draw_arrow(surface, (rect.left + 34, rect.centery), 1, 20, color)


class ButtonList:
    """A vertical group of buttons navigable with the mouse or Up/Down + Enter."""

    def __init__(self, buttons: Sequence[Button], *, focus: int | None = None) -> None:
        self.buttons = list(buttons)
        self.focus = focus
        self._sync()

    def set_focus(self, index: int | None) -> None:
        self.focus = index
        self._sync()

    def _sync(self) -> None:
        for i, b in enumerate(self.buttons):
            b.focused = i == self.focus

    def handle_event(self, event: pygame.event.Event) -> bool:
        if event.type == pygame.KEYDOWN:
            if event.key in (pygame.K_DOWN, pygame.K_s, pygame.K_TAB, pygame.K_RIGHT):
                self.focus = 0 if self.focus is None else (self.focus + 1) % len(self.buttons)
            elif event.key in (pygame.K_UP, pygame.K_w, pygame.K_LEFT):
                self.focus = len(self.buttons) - 1 if self.focus is None else (self.focus - 1) % len(self.buttons)
            elif event.key in (pygame.K_RETURN, pygame.K_KP_ENTER, pygame.K_SPACE):
                self.buttons[self.focus or 0].click(1)
                return True
            else:
                return False
            self._sync()
            return True
        if event.type == pygame.MOUSEMOTION:
            for i, b in enumerate(self.buttons):
                if b.rect.collidepoint(event.pos):
                    self.focus = i
            self._sync()
        return any(b.handle_event(event) for b in self.buttons)

    def draw(self, surface: pygame.Surface) -> None:
        for b in self.buttons:
            b.draw(surface)


class Stepper:
    """A labelled setting row: ``Label      <  value  >``.

    The arrows are clickable; when the row is selected, Left/Right change it.
    ``change`` receives ``-1`` or ``+1``. ``can_change(d)`` (optional) greys out
    an arrow at the end of the range.
    """

    ARROW_W = 44

    def __init__(
        self,
        label: str,
        value: Callable[[], str],
        change: Callable[[int], None],
        rect: pygame.Rect,
        *,
        can_change: Callable[[int], bool] | None = None,
        hint: str = "",
        accent: tuple[int, int, int] = theme.ACCENT,
    ) -> None:
        self.label = label
        self.value = value
        self.change = change
        self.rect = pygame.Rect(rect)
        self.can_change = can_change or (lambda _d: True)
        self.hint = hint
        self.accent = accent
        self.selected = False
        self.hovered_arrow = 0
        self._glow = 0.0
        self._bump = 0.0  # value "pop" when it changes
        self._clock = _Clock()

    @property
    def value_box(self) -> pygame.Rect:
        box = pygame.Rect(0, 0, 340, self.rect.h - 12)
        box.midright = (self.rect.right - 12, self.rect.centery)
        return box

    def arrow_rect(self, direction: int) -> pygame.Rect:
        box = self.value_box
        r = pygame.Rect(0, 0, self.ARROW_W, box.h)
        if direction < 0:
            r.midleft = box.midleft
        else:
            r.midright = box.midright
        return r

    def step(self, direction: int) -> bool:
        if not self.can_change(direction):
            return False
        self.change(direction)
        self._bump = 1.0
        return True

    def handle_event(self, event: pygame.event.Event) -> bool:
        """Mouse handling. Returns True if the row was clicked (so the caller can select it)."""
        if event.type == pygame.MOUSEMOTION:
            self.hovered_arrow = next((d for d in (-1, 1) if self.arrow_rect(d).collidepoint(event.pos)), 0)
        elif event.type == pygame.MOUSEBUTTONDOWN and event.button in (1, 3) and self.rect.collidepoint(event.pos):
            for d in (-1, 1):
                if self.arrow_rect(d).collidepoint(event.pos):
                    self.step(d)
                    break
            else:
                if self.value_box.collidepoint(event.pos):  # click the value itself: step forward / back
                    self.step(1 if event.button == 1 else -1)
            return True
        return False

    def draw(self, surface: pygame.Surface) -> None:
        dt = self._clock.tick()
        target = 1.0 if self.selected else 0.0
        self._glow += (target - self._glow) * min(1.0, dt * 14)
        self._bump = max(0.0, self._bump - dt * 6)

        g = self._glow
        if g > 0.02:
            row_color = theme.mix(theme.PANEL, theme.mix(theme.PANEL_LIGHT, self.accent, 0.18), g)
            pygame.draw.rect(surface, row_color, self.rect, border_radius=theme.RADIUS_S + 2)
            bar = pygame.Rect(self.rect.left, self.rect.top + 8, 4, self.rect.h - 16)
            pygame.draw.rect(surface, theme.mix(theme.PANEL, self.accent, g), bar, border_radius=2)
        label_color = theme.mix(theme.MUTED, theme.TEXT, max(g, 0.35))
        cy = self.rect.centery
        if self.hint:
            theme.draw_text(surface, self.label, theme.FONT_BODY, label_color, bottomleft=(self.rect.left + 24, cy + 4))
            theme.draw_text(surface, self.hint, theme.FONT_TINY, theme.SUBTLE, topleft=(self.rect.left + 24, cy + 6))
        else:
            theme.draw_text(surface, self.label, theme.FONT_BODY, label_color, midleft=(self.rect.left + 24, cy))

        box = self.value_box
        pygame.draw.rect(surface, theme.mix(theme.BG, theme.PANEL_LIGHT, 0.6), box, border_radius=theme.RADIUS_S)
        pygame.draw.rect(
            surface, theme.mix(theme.PANEL_BORDER, self.accent, g * 0.8), box, width=1, border_radius=theme.RADIUS_S
        )
        for d in (-1, 1):
            r = self.arrow_rect(d)
            enabled = self.can_change(d)
            if enabled and self.hovered_arrow == d:
                pygame.draw.rect(surface, theme.mix(theme.PANEL_LIGHT, self.accent, 0.5), r, border_radius=6)
            color = (theme.TEXT if self.hovered_arrow == d or g > 0.5 else theme.MUTED) if enabled else theme.SUBTLE
            if not enabled:
                color = theme.mix(theme.PANEL_LIGHT, theme.SUBTLE, 0.5)
            theme.draw_arrow(surface, r.center, d, 14, color)
        text = self.value()
        size = theme.FONT_BODY
        while size > theme.FONT_TINY and theme.text_size(text, size)[0] > box.w - 2 * self.ARROW_W - 8:
            size -= 2
        theme.draw_text(surface, text, size + round(4 * self._bump), theme.TEXT, center=box.center)


class StepperList:
    """Rows of steppers with a keyboard-selected row (Up/Down to move, Left/Right to change)."""

    def __init__(self, steppers: Sequence[Stepper], selected: int = 0) -> None:
        self.steppers = list(steppers)
        self.selected = selected
        self._sync()

    def _sync(self) -> None:
        for i, s in enumerate(self.steppers):
            s.selected = i == self.selected

    def select(self, index: int) -> None:
        self.selected = index % len(self.steppers)
        self._sync()

    def handle_event(self, event: pygame.event.Event) -> bool:
        if event.type == pygame.KEYDOWN:
            if event.key in (pygame.K_DOWN, pygame.K_s):
                self.select(self.selected + 1)
            elif event.key in (pygame.K_UP, pygame.K_w):
                self.select(self.selected - 1)
            elif event.key in (pygame.K_LEFT, pygame.K_a):
                self.steppers[self.selected].step(-1)
            elif event.key in (pygame.K_RIGHT, pygame.K_d, pygame.K_RETURN, pygame.K_SPACE):
                self.steppers[self.selected].step(1)
            else:
                return False
            return True
        if event.type == pygame.MOUSEMOTION:
            for i, s in enumerate(self.steppers):
                if s.rect.collidepoint(event.pos):
                    self.select(i)
        handled = False
        for i, s in enumerate(self.steppers):
            if s.handle_event(event):
                self.select(i)
                handled = True
        return handled

    def draw(self, surface: pygame.Surface) -> None:
        for s in self.steppers:
            s.draw(surface)
