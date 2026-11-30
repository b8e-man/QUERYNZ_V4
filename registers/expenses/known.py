"""What the publishers' own arithmetic gets wrong, read from each workbook (Arthur, 30 November 2026: "yes" to publishing
these, each with its note, and to a check that passes over exactly these and goes red on anything new).

    LINES    {line key: (note)}                a line whose categories do not add to its own total and is published as printed
    WITHHELD {line key: why}                   one that stays withheld: which figure is wrong is not shown
    TOTALS   {(document, heading, printed, rows_sum): why}   a printed grand total that is not the sum of the lines

A printed figure is never changed. Each key carries the workbook's hash, so a republished workbook is a new case. The causes
are arithmetic: most of these workbooks hold typed numbers, so how the publisher made the mistake is not seen."""

_BAD = "the printed sub total is not the sum of the categories; the categories agree with the release's column totals"
_D12Q4 = "576558dd56dc43cab4f880af81b53e177de68ec049278ca294927498da555480"
_D12Q2 = "6fd1b10f89011b69ad72d0ca20aab2894527f8211901725b036c8b491491dac5"
_D11Q1 = "1709b859513cd2a05bc94800e94b3df65ccf395bdd876489f924fd4feb46a9c6"
_D11Q3 = "ffacea43e2b221be61d6d1ebfe8ab10959e417599207228ef4bc555465d8cfea"
_D11Q4 = "570dd6f5c75dbb938f431a34e2db1b90ea27ff1729eadd3d6c0de527375244f5"
_D12Q1 = "fd97f41e51f2e7a5a3042b3781540ff48f9fab64698b7ec1d5cbae5c8c2b0506"
_D13Q2 = "7165181e2aaa4c5f188e28b0427b11c35a4ee676b790e315c35ae910fba01d11"
_D14Q4 = "23124c10bfee8f89e6188c9ce367f6b4737163a46193b931667a610633b6e586"
_D15Q1 = "bf02cc14adc39480f2e3a9eba701f4fb6551890705165166e99cdb056ad8c760"
_D16Q1 = "9778377090b11b89996d6175593f7465652008bfbd9151ed2f79e1570cb39dd5"
_D16Q2 = "e0e29abb974bc1911bb34568bc130e403e8c7b8edd21b6455fb4d44b663b98c2"
_D16Q3 = "3f2a815f4b7d08924b2ea898958f72b0b48da03ae037834c163669bada44925c"
_D16Q4 = "7489cd9a3aa32b9c91d332df0d1c67c1d2b7584672e2804a8e71d36ec0dda464"
_D17Q1 = "0be1d351e5cd48dd54ec4f3c6a98c4a25289b73e07349c3c269a72bc219ce452"
_D17Q2 = "abb9f860251b4fe983dcc205a2507d6980687c27844ad1a7ef5cd1042e11d441"
_D17Q3 = "7b654c8af67516af3eb787903876eec4772a9f106df907f15eb6aed875407aaa"
_D20Q4 = "02c329657f04ea279bff8032166b61cf7971896da83b5358b38742d829d12c67"
_D22Q2 = "554653eec48ccbf1b84f6c16ba49b20d3a5d6dbe025c0861b87340572addd933"
_D22Q4 = "22e7631e366bfc231b7ea207f8517c1f3a376e6856263f717179493b9509197a"
_D23Q2 = "308414ec55848bb9289b5191f454587410e53ff420a2512a63bce482f0ed9d15"
_D25Q4 = "f40f8f5c344c34e2c91ded0cc2cc23910b2109ac929447967e6423e82e4a645b"
_DUNNE = "the printed sub total leaves out his Out of Wellington cell; the categories agree with the release's column totals"

LINES = {
    f"{_D11Q3}/sheet1/row25": _BAD, f"{_D12Q1}/sheet1/row3": _BAD, f"{_D13Q2}/sheet1/row30": _BAD, f"{_D16Q1}/sheet1/row5": _BAD,
    f"{_D17Q2}/sheet1/row35": _BAD, f"{_D17Q3}/sheet1/row30": _BAD,
    f"{_D20Q4}/sheet1/row41": _BAD, f"{_D20Q4}/sheet1/row42": _BAD, f"{_D20Q4}/sheet1/row43": _BAD, f"{_D20Q4}/sheet1/row44": _BAD,
    f"{_D16Q2}/sheet1/row35": _DUNNE, f"{_D16Q3}/sheet1/row34": _DUNNE, f"{_D17Q1}/sheet1/row37": _DUNNE,
    f"{_D23Q2}/sheet1/row25": "the printed sub total is 0; the categories agree with the release's column totals",
    f"{_D22Q2}/sheet1/row28": "no sub total is printed; the categories agree with the release's column totals",
    f"{_D12Q2}/sheet1/row5": "the Wellington accommodation cell prints 6,940; the party's total and the minister's own sub total need 6,904",
    f"{_D12Q4}/sheet1/row11": "the Out of Wellington cell (103) and the sub total (27,215) are the same as Tony Ryall's two rows below; the party "
                              "total needs about 461, and a sub total of about 55,537",
}
WITHHELD = {
    f"{_D11Q1}/sheet1/row16": "Judith Collins: the sub total is 1,490 above the categories, and the grand total agrees with the sub totals",
    f"{_D14Q4}/sheet1/row20": "Nick Smith: the sub total is 31 above the categories, and the grand total agrees with the sub totals",
    f"{_D14Q4}/sheet1/row24": "Tim Groser: the sub total is 17 above the categories, and the grand total agrees with the sub totals",
    f"{_D14Q4}/sheet1/row26": "Todd McClay: the sub total is 180 above the categories, and the grand total agrees with the sub totals",
}
_SUB, _OOW = "Sub Total Internal Costs", "Out of Wellington Accommodation (Ministers only)"
_OWN = "follows from a minister's own printed sub total"
TOTALS = {
    (_D11Q4, _SUB, 1155908.00, 1157552.00): "the National total leaves out Jo Goodhew's 1,643",
    (_D12Q1, _SUB, 1020387.00, 1020347.00): _OWN + " (John Banks)",
    (_D12Q2, "Wellington Accommodation (Ministers only)", 143833.00, 143867.00): "Pita Sharples's cell, 6,940 for 6,904",
    (_D12Q4, _SUB, 1044489.00, 1016166.00): "Steven Joyce's line carries Tony Ryall's cells",
    (_D12Q4, _OOW, 19578.00, 19220.00): "Steven Joyce's line carries Tony Ryall's cells",
    (_D13Q2, _SUB, 1102196.00, 1102796.58): _OWN + " (Chester Borrows)",
    (_D14Q4, _OOW, 12087.00, 12036.00): "the printed grand total is 51 above the party totals, which equal the lines",
    (_D15Q1, "Domestic Air Travel (Ministers only)", 187408.00, 187108.00): "the printed grand total is 300 above the party totals, which equal the lines",
    (_D16Q1, _SUB, 639861.00, 640426.00): _OWN + " (Te Ururoa Flavell)",
    (_D16Q4, "Domestic Air Travel", 255918.71, 254415.55): "the National total is 1,503.16 above its lines, each of which adds to its own sub total",
    (_D17Q2, _SUB, 1075591.54, 1075266.91): _OWN + " (Peseta Sam Lotu-Iiga)",
    (_D20Q4, _SUB, 658332.00, 661981.22): _OWN + " (four ministers of the 52nd Government)",
    (_D22Q4, "Inter-Parliamentary Office of the Clerk / Grand Total", 131106.00, 296474.00): "the grand total leaves out Labour's 165,368",
    (_D23Q2, _SUB, 754524.90, 752475.90): "not explained: 2,049 above the lines' own sub totals, Rachel Brooking's 0 among them",
    (_D23Q2, "Official Cabinet Approved International Travel ( A )", 608073.81, 607153.81): "not explained: 920, in Labour's total",
    (_D25Q4, "Accommodation / Wellington", 726785.75, 726269.56): "516.19 sits under Wellington in National's total and under Non Wellington in its lines",
    (_D25Q4, "Accommodation / Non Wellington", 122347.96, 122864.15): "516.19 sits under Wellington in National's total and under Non Wellington in its lines",
}


def total_cause(document: str, heading: str, printed, rows_sum):
    """Why this printed total is known not to be its lines' sum, or None: the figures must be exactly the recorded ones."""
    return TOTALS.get((document, heading, round(float(printed), 2), round(float(rows_sum), 2)))
