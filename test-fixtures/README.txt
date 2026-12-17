SYNTHETIC OCR TEST DATASET — PAKISTANI PILGRIMS TO SAUDI ARABIA (HAJJ / UMRAH), UAE TRANSIT
================================================================================================
EVERYTHING HERE IS FICTIONAL. Every page carries the banner
"SYNTHETIC TEST DOCUMENT — NOT VALID FOR TRAVEL". Names use the surname TESTCASE. Passport numbers
start with ZZ, visa/permit/booking numbers start with SYN-, CNIC numbers start with 00000. There are
no real seals, barcodes or QR codes (boxes say "[CODE REMOVED — SYNTHETIC]"). Layouts are invented
and do not copy any official format. Do not use these files for any real application.

CONTENT
- images/<document_type>/*.jpg  : 97 images
- manifest.json                 : full ground truth (fields, pixel boxes, planted issues, references)
- manifest.csv                  : one-line-per-image summary

DOCUMENT TYPES: flight_ticket, hotel_booking, national_id_cnic, passport, travel_insurance, umrah_permit, vaccination_certificate, visa_hajj, visa_saudi_evisa, visa_uae_transit, visa_umrah
Clean files end with _clean. Every other file has exactly one planted problem (or one image-quality
condition) listed in planted_issues, with the field name and, where it is a cross-document problem,
the reference file and the correct value.

THREE TRAVELLERS
T1 Umrah via DXB transit (full set), T2 Hajj direct (full set), T3 tourist eVisa (visa + passport only).

KNOWN LIMITS
- English text only. Arabic and Urdu text is not rendered.
- Documents marked supported_in_project_docs=false (hotel, insurance, vaccination, umrah permit) were
  not named in your documentation; delete them if your app does not accept those types.
- Cross-document checks (ticket vs visa, hotel vs ticket, etc.) assume the clean file of the same
  traveller is uploaded together with the flawed one.
- Requirement-style values (visa durations, vaccine types) are illustrative, not official rules.
