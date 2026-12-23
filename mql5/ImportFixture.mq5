#resource "synthetic.csv" as string Fixture

// Run once in a fresh portable terminal. Refuse to change an existing symbol.
int OnStart()
{
   const string symbol="SYNTH_RANGE_V01";
   if(!CustomSymbolCreate(symbol,"Research")) { Print("Import create error ",GetLastError()); return 1; }
   if(!CustomSymbolSetInteger(symbol,SYMBOL_DIGITS,2)
      || !CustomSymbolSetDouble(symbol,SYMBOL_TRADE_TICK_SIZE,0.01)
      || !CustomSymbolSetDouble(symbol,SYMBOL_TRADE_CONTRACT_SIZE,1)
      || !CustomSymbolSetString(symbol,SYMBOL_CURRENCY_BASE,"USD")
      || !CustomSymbolSetString(symbol,SYMBOL_CURRENCY_PROFIT,"USD")
      || !CustomSymbolSetString(symbol,SYMBOL_CURRENCY_MARGIN,"USD")
      || !CustomSymbolSetInteger(symbol,SYMBOL_TRADE_CALC_MODE,SYMBOL_CALC_MODE_CFD)
      || !SymbolSelect(symbol,true)) { Print("Import properties error ",GetLastError()); return 1; }
   for(int d=1; d<=5; d++)
      if(!CustomSymbolSetSessionQuote(symbol,(ENUM_DAY_OF_WEEK)d,0,0,86400)
         || !CustomSymbolSetSessionTrade(symbol,(ENUM_DAY_OF_WEEK)d,0,0,86400)) return 1;
   string lines[],fields[];
   int count=StringSplit(Fixture,'\n',lines);
   MqlTick ticks[];
   MqlRates rates[];
   for(int i=1;i<count;i++)
   {
      StringTrimRight(lines[i]);
      if(lines[i]=="") continue;
      if(StringSplit(lines[i],',',fields)!=3 || StringSubstr(fields[0],19)!="+00:00") return 1;
      string iso=StringSubstr(fields[0],0,19);
      StringReplace(iso,"-",".");
      StringReplace(iso,"T"," ");
      MqlTick t={};
      t.time=StringToTime(iso);
      t.time_msc=(long)t.time*1000;
      t.bid=StringToDouble(fields[1]);
      t.ask=StringToDouble(fields[2]);
      t.flags=TICK_FLAG_BID|TICK_FLAG_ASK;
      int n=ArraySize(ticks);
      if(t.time<=0 || t.bid<=0 || t.ask<t.bid || (n>0 && t.time<ticks[n-1].time)) return 1;
      ArrayResize(ticks,n+1);
      ticks[n]=t;
      datetime minute=t.time-t.time%60;
      int b=ArraySize(rates)-1;
      if(b<0 || rates[b].time!=minute)
      {
         b++;
         ArrayResize(rates,b+1);
         MqlRates r={};
         r.time=minute;
         r.open=r.high=r.low=t.bid;
         r.spread=(int)MathRound((t.ask-t.bid)*100);
         rates[b]=r;
      }
      rates[b].high=MathMax(rates[b].high,t.bid);
      rates[b].low=MathMin(rates[b].low,t.bid);
      rates[b].close=t.bid;
      rates[b].tick_volume++;
   }
   int n=ArraySize(ticks);
   if(n==0) return 1;
   int bars=CustomRatesUpdate(symbol,rates);
   int quotes=CustomTicksReplace(symbol,ticks[0].time_msc,ticks[n-1].time_msc,ticks);
   PrintFormat("V01IMPORT,%d,%d,error=%d",bars,quotes,GetLastError());
   return (bars==ArraySize(rates) && quotes==n) ? 0 : 1;
}
