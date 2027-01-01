# Why I built PortfolioScope

**[Try the app](https://portfolioanalyzersimple.streamlit.app/)** · 90-second demo: coming soon

It started with a question: is diversification really worth it when tech stocks are going up so fast?

To answer that, I had to work out what "diversified" means. The easy way is to count: five investments must be safer than one. But if all five fall on the same day, what did owning five do for you? I wanted to measure that.

## Five holdings, 1.4 bets

Say a friend shows you this portfolio, with about the same amount of money in each:

- **VOO**, a fund of about 500 large US companies
- **VTI**, a fund of nearly the whole US stock market
- **QQQ**, a fund of about 100 companies, heavy on tech
- **Apple**
- **Microsoft**

It looks careful. Here's what PortfolioScope says:

![PortfolioScope result: 5 holdings act like about 1.4 independent bets](images/five-holdings.png)

*Based on prices from January 2024 to December 2026.*

"Real bets" is my estimate of how many separate risks you're taking. It starts with how evenly your money is spread across companies, then shrinks when your holdings move together.

These move together a lot. VOO and VTI rose and fell almost identically, because the same giant companies make up most of both. QQQ was close behind. Apple and Microsoft were less alike, but all three funds already own them. So I think this is mostly one bet on big US companies, with some extra tech on top.

That doesn't make it a bad portfolio. It just isn't five different bets.

## The row that fooled my CSV reader

I wanted people to be able to upload a file from their brokerage. Then came rows like this made-up one:

```
Symbol,Description,Quantity,Current Value
,EXAMPLE US BOND INDEX TRUST,300,"$4,200.00"
```

There's no ticker, which happens with some retirement-plan funds. My reader depends on tickers, so an early version counted this fund as cash. Nothing crashed. The answer was just wrong.

I couldn't write a rule for every fund name, but a large language model (LLM) can read "US bond index" and suggest a similar public fund. The regular reader still handles every row it understands, and the LLM only sees the rest. The app then shows each swap so you can check it:

| In your file | Stand-in | Details |
|---|---|---|
| EXAMPLE US BOND INDEX TRUST | BND | About $4,200 (value from your file) |

Anything it still can't place is listed under "Needs review" instead of disappearing.

## What I'm still curious about

That 1.4 comes from only three years of prices. Would the same five holdings score the same in a stretch that includes the 2020 crash?

If the number holds steady, you can trust it as a description of your portfolio. If it moves around, one number could make you feel safer than you are, especially if holdings act most alike when markets fall. That's what I want to test next.

If you try the app, tell me your number and whether it surprised you.

---

*For education only, not financial advice.*
