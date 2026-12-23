// Isolated pre-roll for the MT5 minimum history requirement.
// The test starts Jan 5. Only the unused Jan 2 interval is writable here.
int OnStart()
{
   const string name="SYNTH_RANGE_V01";
   if(!SymbolInfoInteger(name,SYMBOL_CUSTOM)) return 1;
   const datetime start=D'2026.01.02 07:00:00';
   MqlRates rates[128], existing[];
   MqlTick ticks[128], old[];
   long first=(long)start*1000, last=first+127*60000;
   if(CopyRates(name,PERIOD_M1,start,start+127*60,existing)>0 ||
      CopyTicksRange(name,old,COPY_TICKS_ALL,first,last)>0) return 1;
   for(int i=0;i<128;i++)
   {
      MqlRates r={};
      r.time=start+i*60;
      r.open=r.high=r.low=r.close=100;
      r.spread=20;
      r.tick_volume=1;
      rates[i]=r;
      MqlTick t={};
      t.time=r.time;
      t.time_msc=(long)t.time*1000;
      t.bid=100;
      t.ask=100.2;
      t.flags=TICK_FLAG_BID|TICK_FLAG_ASK;
      ticks[i]=t;
   }
   int bars=CustomRatesUpdate(name,rates);
   int quotes=CustomTicksReplace(name,first,last,ticks);
   PrintFormat("V01PREROLL,%d,%d",bars,quotes);
   return (bars==128 && quotes==128) ? 0 : 1;
}
