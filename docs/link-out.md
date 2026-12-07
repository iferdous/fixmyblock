# Official Philly311 link-out verification

Verified **December 5, 2026** in headless Google Chrome against Philadelphia's live
service pages and the embedded Philly311 web portal.

## Verified official form

- **Phila.gov entry page:**
  `https://www.phila.gov/services/streets-sidewalks-alleys/report-a-problem-on-a-city-street-sidewalk-or-alley/submit-a-service-request-with-311/`
- **Official web portal URL (`OFFICIAL_311_FORM_URL`):**
  `https://iframe.publicstuff.com/#?client_id=242` (linked directly from `phila.gov` as
  **"Use our web portal"**, powered by Accela / PublicStuff).
- **URL pre-fill support:** **Not supported.**
  - Tested `https://iframe.publicstuff.com/?category=Pothole+Repair#?client_id=242` and
    `https://iframe.publicstuff.com/#?client_id=242&category=Pothole+Repair` in Chrome.
    Both open the top-level category list without selecting or opening a category form.
  - Clicking **Pothole Repair** inside the portal keeps the browser URL unchanged at
    `https://iframe.publicstuff.com/#?client_id=242`.
  - Because URL pre-fill does not work, FixMyBlock opens `OFFICIAL_311_FORM_URL` in a new
    tab and provides a **"Copy category name"** button for the exact portal category name.
- **Fields requested (observed on `Pothole Repair`):**
  - `Address (required)` with interactive map picker
  - Category-specific questions (for `Pothole Repair`: `Exact location`, `Is gas escaping from the hole?`, `Is there running water in the hole?`, `Is the hole on an interstate highway?`, `Is this a bus route?`, `Is the hole in a trolley track area?`, `Is the hole in the bike, driving or parking lane?`, `Describe the hole` / `Approximate size and shape`)
  - `Your Name & Contact Number` (optional contact details)
  - `Description` (`Anything else we should know about the issue?`)
  - `Privacy` (`Private` or `Public`)
  - `Add a photo` file upload
- **Account requirement:** **No account required.** `Log In` / `Sign Up` buttons appear in
  the portal header for optional request tracking, while the service request form and
  `Submit` button load immediately without signing in.

## Portal category names & "what happens next" source of truth

The single source of truth for `service_name`, `agency`, `what_happens_next`, and
`source_url` is [pipeline/routing.csv](../pipeline/routing.csv). Each portal label below was
verified directly inside `https://iframe.publicstuff.com/#?client_id=242` on December 5,
2026:

| `category_id` | Portal category name (copied) | `routing.csv` `service_name` / `service_type` | `what_happens_next` | Verified city source |
| --- | --- | --- | --- | --- |
| `pothole` | `Pothole Repair` | `Street Defect` / `Pothole Repair` | Streets reviews the location and routes defects on state roads to PennDOT when appropriate. | [Report a pothole](https://www.phila.gov/services/streets-sidewalks-alleys/report-a-problem-on-a-city-street-sidewalk-or-alley/report-a-pothole-or-other-street-damage/) |
| `abandoned_vehicle` | `Abandoned Automobile` | `Abandoned Vehicle` / `Abandoned Vehicle` | The Neighborhood Services Unit investigates whether the vehicle meets the city's criteria. | [Abandoned vehicles](https://www.phila.gov/2021-04-19-everything-you-need-to-know-about-abandoned-vehicles-in-philadelphia/) |
| `graffiti` | `Graffiti Removal Request` | `Graffiti Removal` / `Graffiti Removal` | The Graffiti Abatement Team reviews the report and removes graffiti from eligible surfaces. | [Graffiti Abatement Team](https://www.phila.gov/programs/graffiti-abatement-team/) |
| `illegal_dumping` | `Illegal Dumping` | `Illegal Dumping` / `Illegal Dumping` & `Short Dumping` | Philly311 routes reports of dumped material for review and the city may issue a violation. | [Report illegal dumping](https://www.phila.gov/services/trash-recycling-city-upkeep/report-a-problem-with-trash-recycling-or-city-upkeep/report-illegal-dumping/) |
| `streetlight` | `Street Light Out` | `Street Light Outage` / `Street Light Outage` | Philly311 forwards the location and lighting problem to the servicing department. | [Report a street or alley light](https://www.phila.gov/services/streets-sidewalks-alleys/report-a-problem-on-a-city-street-sidewalk-or-alley/report-a-problem-with-a-street-or-alley-light/) |
| `sidewalk` | `Dangerous Sidewalk` | `Dangerous Sidewalk` / `Dangerous Sidewalk` | Philly311 forwards the sidewalk hazard for review. | [Good Neighbor Guide p.19](https://www.phila.gov/media/20241125115930/pchr-good-neighbor-guide-2024-en.pdf#page=19) |
| `missed_trash` | `Rubbish Collection` | `Rubbish/Recyclable Material Collection` / `Rubbish Collection` | After the scheduled pickup window you can report an eligible missed collection to the city. | [Report missed trash](https://www.phila.gov/services/trash-recycling-city-upkeep/report-a-problem-with-trash-recycling-or-city-upkeep/report-missed-trash-or-recycling-pickup/) |
| `vacant_lot` | `Vacant Lot Clean Up` | `Maintenance Complaint` / `Vacant Lot` | An inspector visits the lot and determines whether it violates maintenance rules. | [Request vacant lot cleanup](https://www.phila.gov/services/trash-recycling-city-upkeep/report-a-problem-with-trash-recycling-or-city-upkeep/request-a-vacant-lot-cleanup/) |

## What FixMyBlock does NOT do

- FixMyBlock does **not** call a 311 submission API.
- FixMyBlock does **not** submit a form on anyone's behalf.
- FixMyBlock does **not** create an account or store 311 credentials or contact info.

## Demo link-out verification

- **Verified:** December 5, 2026 in headless Google Chrome against the built Stage 9 demo
  and live local OpenCLIP API.
- **Action tested:** Clicked **Report to Philly 311 →** from the routing card after
  matching a description.
- **Result:** Opened `https://iframe.publicstuff.com/#?client_id=242` in a new tab and
  rendered the live Philly 311 portal containing `Pothole Repair` (no 404 or redirect error).
