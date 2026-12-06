# MassPanel frontend architecture

The panel uses one shared shell, permission-aware navigation and a small set of shared controls. Feature pages own their state and workflows. `frontend/src/app/App.jsx` only composes the session, navigation, lazy page, error boundary and dialog host.

## Where changes belong

| Concern | Location |
| --- | --- |
| Session, permissions, routes and lazy page registry | `frontend/src/app/` |
| Sidebar, top bar and section navigation | `frontend/src/components/layout/` |
| Drawers, confirmation dialogs, action menus, tabs and notices | `frontend/src/components/ui/` |
| Website list, filters, creation wizard and detail sections | `frontend/src/features/websites/` |
| Hosting health, mail diagnostics, automation and server sections | Corresponding folders in `frontend/src/features/` |
| Shared API client and permitted domain selection | `frontend/src/lib/` |
| Design tokens, layout, controls, dialogs and motion | `frontend/src/ui/` |
| Installer markup, style and workflow | `installer/ui/` |

Import the needed module directly. Do not rebuild a central legacy file or a barrel that eagerly loads every feature. New pages join the page registry, route map, permission list and navigation group together. Backend authorization remains authoritative.

## Interaction rules

- Use section navigation for related pages; use contextual tabs to show one task at a time.
- Put infrequent actions in `ActionMenu`, advanced configuration in a named disclosure, and short creation flows in `Drawer`.
- Collect and review inputs before creating a resource. Keep values after failures and allow Back without losing work.
- Await shared confirmation/prompt dialogs. Cancellation must produce no mutation.
- Keep website context in the `domain` query parameter; select only domains returned for the current account.
- Show what a status actually proves: a configured HTTPS mode is not certificate validation, and a file restore rehearsal is not a full-server recovery test.
- Label every control. Preserve keyboard focus when menus and drawers close. Mobile navigation is inert while closed.

## Styling and motion

All shared design decisions start with `ui/tokens.css`. Existing specialist visualization styles are placed in the low-priority `legacy` cascade layer; the shared UI controls override them without accumulating page-specific `!important` rules. New features should use shared classes and small local layout modules.

Page content, drawers, menus and contextual views have brief entrance transitions. Navigation does not wait for an animation. Reduced-motion preferences disable animation and transitions. Native dialog elements supply modal focus containment and Escape handling.

The installer stays self-contained: its Python entrypoint inlines the three adjacent UI files into the response. They must ship together in the source-inclusive release. No new build dependency or external CDN is needed.

## Verification

Run `npm test --prefix frontend`, `npm run build --prefix frontend`, and `python -m unittest discover -s qa`. Build a source-inclusive release and verify its manifest. Browser checks should cover desktop and mobile routes, role restrictions, filter persistence, Next/Back, failed submissions, cancel without mutation, keyboard menus, focus return and reduced motion. A temporary backend with mocked privileged helpers verifies UI wiring; it does not replace installation tests on actual supported operating systems.
