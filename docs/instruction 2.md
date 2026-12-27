# 18. EasyWorship Database Test Fixtures and Import Research

This section is mandatory. Do not begin implementing the EasyWorship importer without first investigating the available real-world database samples and existing import implementations.

## A. Publicly Available Test Database

Use the OpenLP project as the initial source of EasyWorship database test fixtures.

Project: OpenLP 3.0.2

Locate the following directory in its source distribution:

`tests/resources/songs/easyworship/ew6/Databases/Data/`

The directory contains:

- `Songs.db`
- `SongWords.db`

These are actual EasyWorship database test fixtures.

Source reference:
https://miroslav.suchy.cz/fedora/spdx-reports/OpenLP.html

The files are identified in the OpenLP source distribution as public-domain test resources.

IMPORTANT:
The discovered fixture is labelled EasyWorship 6. Do not assume it represents every EasyWorship 7 database version. Use it for initial parser development, then validate the importer against an actual EasyWorship 7 database.

## B. Study Existing Import Implementations

Before implementing a new parser, investigate these projects:

1. Python exporter:
https://github.com/ChristChapelMD/easyworship-song-exporter

2. PHP exporter:
https://github.com/jamesinglis/ew61-export

3. Crater EasyWorship importer:
https://getcrater.org/docs/guides/importing-songs

4. OpenLP source code and its EasyWorship song importer.

Study how they:
- Open and inspect the database files.
- Identify song records.
- Associate song metadata with lyrics.
- Decode RTF-formatted lyrics.
- Preserve section labels.
- Handle slide breaks.
- Extract author and copyright information.
- Handle special characters and different languages.

These projects are research references, not dependencies that must be copied wholesale into our application.

Respect their respective licences.

## C. Database File Detection

Implement support for identifying the following files:

- `Songs.db`
- `SongWords.db`
- `SongWords.dat` where encountered in newer installations.

Do not assume that all versions use identical file extensions or database structures.

The importer should:

1. Allow selection of the EasyWorship Data directory.
2. Detect the expected database files.
3. Validate that the selected files belong together.
4. Inspect their database formats.
5. Verify that required tables exist.
6. Identify compatible versions.
7. Display meaningful errors for unsupported or incomplete database pairs.

A common EasyWorship 7 location is:

`C:\Users\Public\Documents\Softouch\EasyWorship\Default\v6.1\Databases\Data\`

However, allow users to browse for other installation paths and profiles.

## D. Importer Proof of Concept

Before integrating the importer into the desktop interface, create an independent Python proof of concept.

The proof of concept must:

1. Open the supplied sample database pair in read-only mode.
2. Identify the database engine.
3. List the available tables and their columns.
4. Identify song records.
5. Match songs to their lyrics.
6. Extract song titles and metadata.
7. Decode the lyrics correctly.
8. Preserve verse, chorus and bridge labels.
9. Preserve slide ordering and manual breaks.
10. Export the extracted songs into structured JSON for inspection.

Create a report showing:

- Number of songs detected.
- Number successfully extracted.
- Number with missing metadata.
- Number with missing lyrics.
- Number with parsing errors.
- Examples of successfully extracted songs.

Do not fabricate sample results.

## E. EasyWorship 7 Compatibility Testing

After the initial parser works with the public fixture, obtain an actual EasyWorship 7 database pair for compatibility testing.

Use a real test installation or a database supplied by the project owner.

Compare:
- Table structures.
- Column names and data types.
- Primary and foreign keys.
- Record relationships.
- RTF storage and encoding.
- Slide-break representation.
- Metadata availability.

Implement version-aware parsing where necessary.

Do not claim EasyWorship 7 support until the parser successfully processes an actual EasyWorship 7 database.

## F. Test Suite

Maintain a dedicated test-data directory:

`tests/fixtures/easyworship/`

Organize it by version:

- `ew6/`
- `ew7/`

Include:
- Database fixtures.
- Expected extracted JSON.
- Parser tests.
- Unicode tests.
- Missing metadata tests.
- Corrupt database tests.
- Duplicate detection tests.

Keep test fixtures separate from production application data.

Never modify the original EasyWorship database files. Always work from copies or open them read-only.

## G. Importer Completion Criteria

The EasyWorship importer is considered complete only when:

1. It successfully imports the public test fixture.
2. It successfully imports a verified EasyWorship 7 database.
3. Song titles and lyrics are correctly associated.
4. Section labels and slide breaks are preserved.
5. Metadata is extracted where available.
6. Duplicate detection works.
7. Imported songs are saved into our own SQLite database.
8. The application can subsequently manage those songs without EasyWorship.

Do not move on to declaring the importer complete based on successful database opening alone.