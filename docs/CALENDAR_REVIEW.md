# Preliminary weekday gap review — not an approved calendar

Review date: 2026-12-20. The default 07:00–15:00 UTC bar-presence audit flags incomplete sessions without inferring closures. Contemporary broker notices can corroborate plausible holiday closures but cannot determine the actual calendar of HistData's quote source or the eventual execution venue. Do not feed this evidence list into the audited calendar as if it were verified classifications of all weekdays.

| UTC date | Contemporary independent evidence (other venues) | Review status |
| --- | --- | --- |
| 2016-01-01 | [JFD Brokers New Year schedule](https://www.jfdbrokers.com/en/about-jfd/company-news/market-holidays-for-new-year-2015-2016) lists an extended closure of its XAUUSD mini contract. | Holiday plausible; source/venue confirmation pending |
| 2016-03-25 | [FXCL metals schedule](https://www.fxclearing.com/news/read/good-friday-metals-schedule) reports its gold/silver closure between 01:00 and 23:00 server time. | Holiday plausible; source/venue confirmation pending |
| 2016-12-26 | [RoboForex holiday metals schedule](https://roboforex.com/es/about/company/news/show/834-schedule-trade-change-ny-01-2017/) lists no metals trading on December 26. | Holiday plausible; source/venue confirmation pending |
| 2017-01-02 | [OANDA TMS Brokers holiday trading hours](https://www.tmsbrokers.com/news/holiday-trading-hours) lists XAUUSD closed on January 2. | Holiday plausible; source/venue confirmation pending |
| 2017-04-14 | [xChief metals holiday schedule](https://www.xchief.com/about/news/good-friday-04-2017/) lists trading closed on April 14. | Holiday plausible; source/venue confirmation pending |
| 2017-12-25 | [RoboForex holiday metals schedule](https://roboforex.com/about/company/news/show/7745-schedule-trade-changes-ny-2018/) lists no XAUUSD trading on December 25. | Holiday plausible; source/venue confirmation pending |
| 2018-01-01 | [RoboForex holiday metals schedule](https://roboforex.com/about/company/news/show/7745-schedule-trade-changes-ny-2018/) lists no XAUUSD trading on January 1. | Holiday plausible; source/venue confirmation pending |
| 2018-03-30 | [FXCL Good Friday notice](https://www.fxclearing.com/news/read/metals-schedule-changes-good-friday-2018) lists XAUUSD unavailable on March 30. | Holiday plausible; source/venue confirmation pending |
| 2018-12-25 | [Swissquote year-end schedule](https://resources.swissquote.com/sites/default/files/2018-12/forex-hours-end-of-year-2018-2019-en.pdf) lists precious-metals pricing unavailable on December 25. | Holiday plausible; source/venue confirmation pending |
| 2020-01-01 | [Tickmill holiday schedule](https://www.tickmill.com/eu/news/2019-holiday-season-trading-schedule-changes) lists XAUUSD closed on January 1. | Holiday plausible; source/venue confirmation pending |

The 2016–2018 and January 2020 file audit identified precisely these ten dates as lacking all 33 default-session bar starts. They are corroborated holiday candidates, not verified HistData closures.

If the source venue and eventual execution venue are different, reconcile the calendars separately. For partial sessions, verify actual UTC boundaries, including server-time conversion and daylight-saving effects. The date list is not a full weekday calendar, and it is not evidence that every other day had uninterrupted quotes. The independent midpoint comparison and execution validations remain separate tasks. Keep any actual data-derived review reports in ignored local directories.
