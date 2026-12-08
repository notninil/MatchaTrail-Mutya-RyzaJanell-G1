# MatchaTrail SDD source

The [approved PDF](MatchaTrail-Mutya-RyzaJanell-G1-SDD.pdf) is version 1.1. Open [MatchaTrail-SDD.html](MatchaTrail-SDD.html) from a local checkout to preview the editable document. The HTML contains the narrative and page layout. [MatchaTrail-SDD-content.js](MatchaTrail-SDD-content.js) contains the feature, business rule, relationship and data dictionary tables, and the vector ERD. It also generates the page numbers and linked table of contents. The [hosted verification record](MatchaTrail-SDD-Hosted-Verification.txt) lists all 13 authenticated checks separately.

## Render the PDF

1. Keep the HTML, JavaScript and `assets` directory together. The repository includes the institutional cover image from the supplied Homeward template and the Play Regular and Bold fonts under the [SIL Open Font License](assets/OFL.txt).
2. Use the Aptos Regular and Bold fonts from Microsoft's official local-installation package for the contents and page numbers. The source can use system-installed Aptos. For a portable render, copy the HTML, JavaScript and assets into a local scratch folder and add `Aptos.ttf` and `Aptos-Bold.ttf` to its `assets` directory. Keep those proprietary font files outside the repository. The approved PDF embeds the fonts needed to display the document. [Microsoft Aptos Fonts](https://www.microsoft.com/en-us/download/details.aspx?id=106087)
3. Open the HTML in Chromium and print to PDF at A4 and 100% scale. Use no page margins, disable browser headers and footers, and enable background graphics. The source controls its 72-point text margins and pagination. The approved PDF uses exact 210 × 297 mm page boxes.
4. Check the result against the approved PDF. It has 15 pages and four linked contents entries on page 3 pointing to pages 4, 7, 9 and 11. PDF metadata may differ between renders.
