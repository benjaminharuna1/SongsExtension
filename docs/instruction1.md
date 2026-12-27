# PROJECT MASTER PROMPT: EasyWorship–vMix Bridge

## 1. Project Overview

Build a lightweight, standalone Windows desktop application called **EasyWorship–vMix Bridge**.

The application is designed to help church media operators manage worship songs and display their lyrics directly in vMix without needing to launch EasyWorship during church services.

The application will maintain its own independent song database using SQLite. It will support importing existing songs from EasyWorship 7, importing supported EasyWorship song files, and manually creating songs within the application.

The application will communicate with vMix through a locally hosted HTML presentation page loaded using vMix Browser Input.

The first release will focus exclusively on song management and presentation. However, the architecture must be modular enough to accommodate future modules such as:

- Bible verses.
- Church announcements.
- Sermon presentations.
- Event information.
- Other presentation content.

Do not implement these future modules in the first release.

## 2. Core Product Objectives

The application must:

1. Operate independently without requiring EasyWorship to be installed or running after songs have been imported.
2. Maintain its own SQLite song database.
3. Import songs from EasyWorship 7.
4. Support importing individual EasyWorship song files where their formats are verified.
5. Allow users to create, edit, categorize and delete songs.
6. Automatically generate presentation slides from song lyrics.
7. Provide a preview of slides before sending them to vMix.
8. Display lyrics in vMix through Browser Input.
9. Support live slide navigation.
10. Work offline without requiring cloud services or subscriptions.

**Important architectural decision:** Never directly read from or write to the live EasyWorship database. EasyWorship is an import source only. All subsequent song management happens inside our application.

## 3. Recommended Technology Stack

Prioritize lightweight implementation and low resource consumption.

- Programming language: Python.
- Desktop interface: PySide6.
- Database: SQLite.
- Database access: SQLAlchemy or SQLite3.
- Local web server: Flask.
- Live communication: WebSocket.
- Frontend presentation: HTML, CSS and vanilla JavaScript.
- vMix integration: Browser Input and vMix HTTP API.
- Packaging: PyInstaller.

Avoid unnecessary frameworks, microservices, cloud infrastructure and complex dependencies.

The application should be packaged as a standalone Windows executable.

Keep the backend and presentation frontend logically separated.

## 4. Application Interface

Create a professional, modern, dark-themed desktop interface.

The interface should be simple enough for church media operators to understand without technical training.

### Main Navigation

The initial release should contain:

1. Dashboard.
2. Song Library.
3. Import Songs.
4. Categories.
5. Presentation.
6. Settings.

### Dashboard

Display:

- Total songs.
- Number of categories.
- Recently added songs.
- Recently presented songs.
- vMix connection status.
- Quick access to the song library and presentation interface.

Avoid unnecessary charts and decorative dashboard elements.

### Song Library

Provide:

- Search by song title.
- Search by lyrics.
- Search by author.
- Filter by category.
- Sort alphabetically.
- Recently added songs.
- Recently used songs.

Each song entry should display its title, author (where available), category and source.

Allow users to open, edit, duplicate and delete songs.

### Song Editor

Users should be able to create and edit songs.

Song information should include:

- Song title.
- Author.
- Copyright information.
- CCLI number (optional).
- Category.
- Tags.
- Song lyrics.
- Notes.

Support structured lyric sections:

- Verse 1.
- Chorus.
- Verse 2.
- Bridge.
- Pre-Chorus.
- Outro.
- Custom sections.

Users must be able to add, remove, rename and reorder sections.

Provide a slide preview while editing.

Support manual slide breaks so users can control how lyrics are distributed across presentation slides.

## 5. EasyWorship 7 Import Engine

This is a critical component.

Build an import system that allows users to import their existing song libraries from EasyWorship 7.

Support the following import methods:

### A. Database Import

Allow users to:

- Automatically detect the EasyWorship 7 data directory where possible.
- Browse and select the EasyWorship database directory.
- Select the appropriate database files.
- Inspect available songs before importing.
- Select individual songs or import the entire library.

Investigate and identify the actual EasyWorship 7 database engine, schemas and relationships before implementing the parser.

Do not assume that the database is SQLite simply because its filenames end in `.db`.

The commonly encountered database files include Songs.db and SongWords.db, but verify their actual format and structure.

Never modify the original EasyWorship database.

### B. Individual Song File Import

Implement support for verified EasyWorship song export formats.

Do not invent file format specifications or assume that every EasyWorship extension has the same internal structure.

Create a modular parser architecture so additional formats can be supported later.

### C. Import Preview

Before importing, display:

- Song title.
- Author.
- Number of lyric sections.
- Existing duplicate status.
- Import status.

Allow users to select which songs to import.

### D. Duplicate Detection

Use normalized song titles and lyrics to identify possible duplicates.

Support:

- Skip duplicate.
- Replace existing song.
- Keep both.
- Review manually.

Do not automatically overwrite locally edited songs.

### E. Library Synchronization

Provide three operations:

1. Initial import.
2. Refresh imported library.
3. Re-import an individual song.

Track:

- Original source.
- Original EasyWorship song ID where available.
- Last import date.
- Source content hash.
- Local modification status.

If an imported song has been modified locally, preserve the local version and request confirmation before replacing it with an updated source version.

Songs removed from EasyWorship must not automatically be deleted from our application.

Maintain an import history and report.

## 6. Internal Database Design

Use SQLite as the application's primary database.

Design a normalized database schema.

Suggested tables:

### songs

- id
- title
- author
- copyright
- ccli_number
- category_id
- notes
- source_type
- created_at
- updated_at

### song_sections

- id
- song_id
- section_type
- section_label
- content
- position

### song_slides

- id
- song_id
- section_id
- slide_content
- position
- formatting_overrides

### categories

- id
- name
- description
- created_at

### song_sources

- id
- song_id
- source_type
- source_identifier
- source_hash
- last_imported_at
- locally_modified

### import_history

- id
- source
- imported_count
- skipped_count
- updated_count
- failed_count
- import_date
- report

Use database migrations or a versioned schema strategy.

Add indexes for common search operations.

Use foreign keys and appropriate cascading rules.

## 7. Song Presentation Engine

The presentation engine is one of the most important parts of the application.

It should be independent of the song management interface.

### Presentation Interface

Create a three-panel layout:

**Left panel: Song Library**
- Search songs.
- Browse categories.
- Select songs.
- View recently used songs.

**Centre panel: Slide Preview**
- Display all slides belonging to the selected song.
- Show slide thumbnails or numbered slide entries.
- Select any slide.
- Preview the selected slide.

**Right panel: Live Controls**
- Previous slide.
- Next slide.
- Go Live.
- Clear Screen.
- Connection status.
- Presentation status.

### Slide Generation

Automatically generate slides from song sections.

Allow configurable:

- Maximum lines per slide.
- Maximum characters per line.
- Font size.
- Line spacing.
- Text alignment.

Preserve manual slide breaks.

Do not split words unnecessarily.

Do not automatically combine unrelated lyric sections.

Allow users to override generated slides manually.

### Live Presentation Behaviour

When a song is selected, its slides should become available for navigation.

Selecting a slide should update the presentation preview.

Clicking Go Live should display that slide in vMix.

Previous and Next should update the live output immediately.

Clear Screen should remove the displayed lyrics without removing the selected song.

Support keyboard shortcuts:

- Right Arrow: Next slide.
- Left Arrow: Previous slide.
- Space: Next slide.
- Escape: Clear output.
- Enter: Send selected slide live.

Prevent accidental duplicate keyboard events.

## 8. vMix Integration

Use vMix Browser Input as the primary output method.

Do not use NDI for the initial release.

Do not use XML title data sources as the primary display method.

### Architecture

The application should start a lightweight local HTTP server.

Expose a presentation URL similar to:

http://127.0.0.1:8765/lyrics

This URL will be entered into vMix as a Browser Input.

Create an HTML/CSS/JavaScript presentation page.

The page must:

- Have a transparent background.
- Display lyrics without visible page elements.
- Support large, readable typography.
- Support horizontal and vertical alignment.
- Support custom fonts.
- Support configurable text positioning.
- Automatically update when a new slide is sent.
- Avoid unnecessary animations.
- Work reliably in vMix's Chromium browser environment.

### Communication

Use WebSocket for live communication between the desktop application and the local presentation page.

The presentation page should receive structured messages containing:

- Song title.
- Current slide.
- Slide content.
- Formatting settings.
- Visibility state.

Use the vMix HTTP API for basic integration and connection management where appropriate.

Allow users to configure:

- vMix IP address.
- vMix HTTP API port.
- Browser Input identification.
- Connection status.

Support localhost and LAN deployment.

### Important

The HTML presentation page must remain lightweight.

Do not reload the entire browser page every time the lyrics change.

Update only the relevant presentation content through JavaScript.

## 9. Presentation Appearance and Formatting

Provide configurable display themes.

Initial themes:

- White text with subtle shadow.
- White text with dark outline.
- Custom text colour.
- Custom font.
- Custom background where required.

Allow the operator to adjust:

- Font family.
- Font size.
- Font weight.
- Text colour.
- Text alignment.
- Line spacing.
- Horizontal position.
- Vertical position.
- Text container width.

Save presentation settings locally.

The default theme should use white text, centred alignment and a transparent background.

## 10. Settings

Include the following settings:

### Application Settings
- Database location.
- Backup location.
- Start local server automatically.
- Launch presentation interface.

### Import Settings
- Default import behaviour.
- Duplicate handling.
- Import history.

### vMix Settings
- Host address.
- API port.
- Browser Input details.
- Test connection.

### Presentation Settings
- Default theme.
- Font.
- Font size.
- Alignment.
- Slide layout.

## 11. Backup and Recovery

Implement automatic local database backups.

Allow users to:

- Back up the database manually.
- Restore a previous backup.
- Configure backup frequency.
- Export their song library.
- Import a previous application backup.

Never overwrite the only available backup.

## 12. Application Architecture and Code Organization

Use a modular project structure.

Separate:

- Desktop UI.
- Database models.
- Database services.
- EasyWorship import parsers.
- Import synchronization.
- Song management.
- Slide generation.
- Presentation engine.
- Web server.
- WebSocket communication.
- vMix integration.
- Application settings.

Do not place the entire application inside one Python file.

Use clear service boundaries and avoid unnecessary abstraction.

All database operations should go through dedicated services.

Keep the presentation engine independent of the desktop interface.

## 13. Performance Requirements

The application must:

- Start quickly.
- Consume minimal memory.
- Operate without internet access.
- Handle thousands of songs.
- Search efficiently.
- Avoid unnecessary background processes.
- Avoid unnecessary polling.
- Recover gracefully if vMix disconnects.
- Preserve the selected song and presentation state where appropriate.

The local web server should only run while needed.

## 14. Future Expansion

Do not implement these modules yet.

However, design the architecture to support:

- Bible verses.
- Announcements.
- Sermon notes.
- Event presentations.
- Other media content.

These modules should eventually reuse the same presentation engine and vMix integration.

Do not force every future content type into the song database structure.

Use a modular content-provider architecture.

## 15. Development Methodology

Develop the application incrementally.

Do not attempt to generate the entire application in one step.

Follow this sequence:

**Phase 1: Foundation**
- Set up the project.
- Create the desktop application.
- Configure SQLite.
- Implement database models and migrations.
- Build the main navigation.

**Phase 2: Song Management**
- Build song creation.
- Build editing and deletion.
- Implement categories.
- Implement search.
- Implement song library views.

**Phase 3: EasyWorship Import**
- Investigate EasyWorship 7 database files.
- Identify supported database formats.
- Build and test database parsers.
- Implement import preview.
- Implement duplicate detection.
- Implement synchronization.

**Phase 4: Presentation Engine**
- Build slide generation.
- Build slide preview.
- Implement manual slide management.
- Implement navigation controls.

**Phase 5: vMix Integration**
- Build the local web server.
- Create the transparent lyrics page.
- Implement WebSocket communication.
- Integrate vMix API.
- Test live presentation.

**Phase 6: Packaging**
- Package for Windows.
- Test on a clean Windows installation.
- Verify offline operation.
- Test database backup and recovery.
- Test long-running presentation sessions.

## 16. Quality Requirements

- Write clean, maintainable code.
- Use type hints where appropriate.
- Handle exceptions properly.
- Validate imported data.
- Never modify original EasyWorship files.
- Never silently discard user data.
- Include meaningful error messages.
- Add tests for database operations, imports and slide generation.
- Document setup and installation.
- Do not use placeholder functionality for core features.
- Do not claim a feature works until it has been tested.

## 17. First Development Task

Before implementing the complete application:

1. Examine the development environment.
2. Create the project structure.
3. Establish the SQLite schema.
4. Build a working desktop application shell.
5. Implement manual song creation and editing.
6. Implement a functional song library.
7. Demonstrate that songs can be saved, searched, edited and deleted.

Then investigate the actual EasyWorship 7 database format and develop a proof-of-concept import parser using sample database files.

Do not invent the EasyWorship database schema.

Do not proceed to vMix integration until the song management foundation is working.

At the end of each development phase, provide:
- Completed features.
- Files created or modified.
- Tests performed.
- Known limitations.
- Next development tasks.

**Final Product Goal:**

Deliver a lightweight, reliable, offline-first Windows application that allows church media operators to manage worship songs independently, import existing EasyWorship song libraries and present lyrics professionally through vMix Browser Input without needing to run EasyWorship during services.