// Original offline-research export utility. No trading functions, DLLs, or network APIs.
// Copy into MQL5/Scripts, compile locally and run ONLY in a connected demo terminal.
#property strict
#property script_show_inputs
#property version "1.00"

input string ExportTag = "demo_gap_sample";
input datetime RawStart = D'2023.03.01 00:00:00';
input datetime RawEndExclusive = D'2023.03.02 00:00:00';
input bool ConfirmDemoLocalResearch = false;

bool SafeTag(const string value)
{
   if(StringLen(value)<1 || StringLen(value)>64) return false;
   for(int i=0;i<StringLen(value);i++)
   {
      ushort c=StringGetCharacter(value,i);
      if(!((c>=48 && c<=57)||(c>=65 && c<=90)||(c>=97 && c<=122)||c==95||c==45)) return false;
   }
   return true;
}

bool SameDemo(const long login)
{
   return !IsStopped() && TerminalInfoInteger(TERMINAL_CONNECTED)!=0 &&
          AccountInfoInteger(ACCOUNT_TRADE_MODE)==ACCOUNT_TRADE_MODE_DEMO &&
          AccountInfoInteger(ACCOUNT_LOGIN)==login;
}

bool Put(const int h,const string key,const string value)
{
   return FileWrite(h,key,value)>0;
}

bool DoubleProperty(const int h,const string key,const ENUM_SYMBOL_INFO_DOUBLE field)
{
   double v;
   return SymbolInfoDouble(_Symbol,field,v) && MathIsValidNumber(v) && Put(h,key,DoubleToString(v,16));
}

bool IntegerProperty(const int h,const string key,const ENUM_SYMBOL_INFO_INTEGER field)
{
   long v;
   return SymbolInfoInteger(_Symbol,field,v) && Put(h,key,IntegerToString(v));
}

bool CurrencyProperty(const int h,const string key,const ENUM_SYMBOL_INFO_STRING field)
{
   string v;
   return SymbolInfoString(_Symbol,field,v) && StringLen(v)>0 && SafeTag(v) && Put(h,key,v);
}

bool WriteSpec(const int h,const long login,const ulong start,const ulong finish,const long rows)
{
   if(!SameDemo(login)) return false;
   if(FileWrite(h,"key","value")==0 ||
      !Put(h,"schema_version","1") || !Put(h,"account_mode","demo") ||
      !Put(h,"symbol",_Symbol) || !Put(h,"timestamp_basis","raw_terminal_epoch_milliseconds") ||
      !Put(h,"raw_start_ms",IntegerToString((long)start)) || !Put(h,"raw_end_exclusive_ms",IntegerToString((long)finish)) ||
      !Put(h,"tick_rows",IntegerToString(rows)) || !Put(h,"copy_mode","COPY_TICKS_ALL") ||
      !Put(h,"snapshot_utc_seconds",IntegerToString((long)TimeGMT())) ||
      !DoubleProperty(h,"contract_size",SYMBOL_TRADE_CONTRACT_SIZE) || !DoubleProperty(h,"point",SYMBOL_POINT) ||
      !DoubleProperty(h,"tick_size",SYMBOL_TRADE_TICK_SIZE) || !DoubleProperty(h,"tick_value_profit",SYMBOL_TRADE_TICK_VALUE_PROFIT) ||
      !DoubleProperty(h,"tick_value_loss",SYMBOL_TRADE_TICK_VALUE_LOSS) ||
      !DoubleProperty(h,"volume_min",SYMBOL_VOLUME_MIN) || !DoubleProperty(h,"volume_max",SYMBOL_VOLUME_MAX) ||
      !DoubleProperty(h,"volume_step",SYMBOL_VOLUME_STEP) || !DoubleProperty(h,"volume_limit",SYMBOL_VOLUME_LIMIT) ||
      !IntegerProperty(h,"digits",SYMBOL_DIGITS) || !IntegerProperty(h,"stops_level_points",SYMBOL_TRADE_STOPS_LEVEL) ||
      !IntegerProperty(h,"freeze_level_points",SYMBOL_TRADE_FREEZE_LEVEL) || !IntegerProperty(h,"trade_calc_mode",SYMBOL_TRADE_CALC_MODE) ||
      !DoubleProperty(h,"margin_initial",SYMBOL_MARGIN_INITIAL) || !DoubleProperty(h,"margin_maintenance",SYMBOL_MARGIN_MAINTENANCE) ||
      !IntegerProperty(h,"swap_mode",SYMBOL_SWAP_MODE) || !DoubleProperty(h,"swap_long",SYMBOL_SWAP_LONG) ||
      !DoubleProperty(h,"swap_short",SYMBOL_SWAP_SHORT) || !IntegerProperty(h,"swap_rollover_3days",SYMBOL_SWAP_ROLLOVER3DAYS) ||
      !CurrencyProperty(h,"currency_base",SYMBOL_CURRENCY_BASE) || !CurrencyProperty(h,"currency_profit",SYMBOL_CURRENCY_PROFIT) ||
      !CurrencyProperty(h,"currency_margin",SYMBOL_CURRENCY_MARGIN)) return false;

   // Current recurring trade sessions, not a historical calendar. Preserve raw clock seconds.
   for(int d=0;d<7;d++)
   {
      int n=0;
      for(uint k=0;k<32;k++)
      {
         datetime from,to;
         if(!SymbolInfoSessionTrade(_Symbol,(ENUM_DAY_OF_WEEK)d,k,from,to)) break;
         if(!Put(h,StringFormat("session_%d_%d",d,(int)k),IntegerToString((long)from)+":"+IntegerToString((long)to))) return false;
         n++;
      }
      if(n==32 || !Put(h,StringFormat("session_count_%d",d),IntegerToString(n))) return false;
   }
   // These are static account-mode parameters only, not balance, login, name, server or positions.
   if(!SameDemo(login) ||
      !Put(h,"account_currency",AccountInfoString(ACCOUNT_CURRENCY)) ||
      !Put(h,"account_leverage",IntegerToString(AccountInfoInteger(ACCOUNT_LEVERAGE))) ||
      !Put(h,"account_margin_mode",IntegerToString(AccountInfoInteger(ACCOUNT_MARGIN_MODE))) ||
      !Put(h,"account_stopout_mode",IntegerToString(AccountInfoInteger(ACCOUNT_MARGIN_SO_MODE))) ||
      !Put(h,"account_margin_call",DoubleToString(AccountInfoDouble(ACCOUNT_MARGIN_SO_CALL),16)) ||
      !Put(h,"account_stopout",DoubleToString(AccountInfoDouble(ACCOUNT_MARGIN_SO_SO),16))) return false;
   // Marker last. Importer refuses any missing fields, invalid counts, or partial marker.
   return SameDemo(login) && Put(h,"status","complete");
}

void OnStart()
{
   // Do not request history or write files until demo-only gating and explicit consent pass.
   if(!ConfirmDemoLocalResearch || AccountInfoInteger(ACCOUNT_TRADE_MODE)!=ACCOUNT_TRADE_MODE_DEMO ||
      TerminalInfoInteger(TERMINAL_CONNECTED)==0)
   {
      Print("Refused: connected demo account and explicit research confirmation required.");
      return;
   }
   const long login=AccountInfoInteger(ACCOUNT_LOGIN); // transient guard only, never exported or printed
   if(login<=0 || !SafeTag(ExportTag) || StringFind(_Symbol,"XAUUSD")!=0 ||
      RawStart<=0 || RawEndExclusive<=RawStart || RawEndExclusive-RawStart>31*86400 ||
      RawEndExclusive>TimeGMT())
   {
      Print("Refused: safe tag, XAUUSD chart, and historical range of at most 31 days required.");
      return;
   }
   string ticks_name=ExportTag+"_ticks.csv",chunks_name=ExportTag+"_chunks.csv",spec_name=ExportTag+"_spec.csv";
   if(FileIsExist(ticks_name)||FileIsExist(chunks_name)||FileIsExist(spec_name))
   {
      Print("Refused: export tag already exists; preserve earlier files and use a new tag.");
      return;
   }
   if(!SameDemo(login)) return;
   int th=FileOpen(ticks_name,FILE_WRITE|FILE_CSV|FILE_ANSI,',',CP_UTF8);
   int ch=FileOpen(chunks_name,FILE_WRITE|FILE_CSV|FILE_ANSI,',',CP_UTF8);
   if(th==INVALID_HANDLE || ch==INVALID_HANDLE)
   {
      if(th!=INVALID_HANDLE) FileClose(th);
      if(ch!=INVALID_HANDLE) FileClose(ch);
      Print("Export file creation failed; no completion marker."); return;
   }
   bool ok=(FileWrite(th,"time_msc","bid","ask","flags")>0 &&
            FileWrite(ch,"from_ms","end_exclusive_ms","rows","error")>0);
   ulong start=(ulong)RawStart*1000, finish=(ulong)RawEndExclusive*1000;
   long total=0,previous=-1;
   MqlTick raw[];
   for(ulong from=start;ok && from<finish;)
   {
      if(!SameDemo(login)) { ok=false; break; }
      ulong until=from+3600000;
      if(until>finish) until=finish;
      ResetLastError();
      int n=CopyTicksRange(_Symbol,raw,COPY_TICKS_ALL,from,until-1);
      int err=GetLastError();
      if(n<0 || err!=0 || ArraySize(raw)<n || n>1000000 || !SameDemo(login))
      {
         PrintFormat("History request failed or incomplete, error %d; no completion marker.",err);
         ok=false; break;
      }
      for(int i=0;i<n;i++)
      {
         long ms=raw[i].time_msc;
         if(ms<0 || (ulong)ms<from || (ulong)ms>=until || ms<previous ||
            !MathIsValidNumber(raw[i].bid) || !MathIsValidNumber(raw[i].ask) ||
            FileWrite(th,IntegerToString(ms),DoubleToString(raw[i].bid,16),DoubleToString(raw[i].ask,16),IntegerToString((long)raw[i].flags))==0)
         { ok=false; break; }
         previous=ms;
      }
      if(!ok || FileWrite(ch,IntegerToString((long)from),IntegerToString((long)until),IntegerToString(n),"0")==0) { ok=false; break; }
      total+=n;
      from=until;
   }
   FileFlush(th); FileFlush(ch); FileClose(th); FileClose(ch);
   if(!ok || total<=0 || !SameDemo(login)) { Print("Incomplete/empty export: keep files for review, no completion marker."); return; }
   int sh=FileOpen(spec_name,FILE_WRITE|FILE_CSV|FILE_ANSI,',',CP_UTF8);
   if(sh==INVALID_HANDLE) return;
   ok=WriteSpec(sh,login,start,finish,total);
   FileFlush(sh); FileClose(sh);
   if(!ok) Print("Specification incomplete; import must refuse this export.");
   else Print("Demo research export completed; verify files offline before relying on them.");
}
