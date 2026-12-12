export type AutomationTemplateOS = 'macos' | 'kali' | 'any';

export type AutomationTemplate = {
	id: string;
	os: AutomationTemplateOS;
	name: string;
	description: string;
	prompt: string;
	/** Same format the schedule picker understands, e.g. FREQ=DAILY;BYHOUR=9;BYMINUTE=0 */
	rrule: string;
};

export const AUTOMATION_OS_LABELS: Record<AutomationTemplateOS, string> = {
	macos: 'macOS',
	kali: 'Kali Linux',
	any: 'Any system'
};

export const AUTOMATION_TEMPLATES: AutomationTemplate[] = [
	// ---------------------------------------------------------------- macOS
	{
		id: 'mac-health',
		os: 'macos',
		name: 'Mac health check',
		description: 'Disk, memory, battery and pending updates',
		rrule: 'FREQ=WEEKLY;BYDAY=MO;BYHOUR=9;BYMINUTE=0',
		prompt:
			'Run a health check on this Mac using safe, read-only commands (df -h, vm_stat, pmset -g batt, system_profiler SPPowerDataType, softwareupdate -l). Report free disk space, memory pressure, battery cycle count and condition, and any pending macOS updates. Flag anything that needs attention and suggest the fix.'
	},
	{
		id: 'mac-brew',
		os: 'macos',
		name: 'Homebrew update report',
		description: 'Outdated formulae and casks, with upgrade advice',
		rrule: 'FREQ=WEEKLY;BYDAY=SA;BYHOUR=10;BYMINUTE=0',
		prompt:
			'Run `brew update` and `brew outdated --verbose`. List outdated formulae and casks, mark which upgrades look risky (major version jumps, tools I rely on), and give me the exact `brew upgrade` commands for the safe ones. Do not upgrade anything yourself.'
	},
	{
		id: 'mac-cleanup',
		os: 'macos',
		name: 'Storage cleanup report',
		description: 'Finds large files, caches and old downloads',
		rrule: 'FREQ=MONTHLY;BYMONTHDAY=1;BYHOUR=10;BYMINUTE=0',
		prompt:
			'Find what is using disk space on this Mac: the 15 largest folders in my home directory (du), the size of ~/Library/Caches, ~/Downloads files older than 90 days, and Xcode/Docker leftovers if present. Report sizes and propose what is safe to delete. Do not delete anything; give me the commands.'
	},
	{
		id: 'mac-backup',
		os: 'macos',
		name: 'Backup status check',
		description: 'Confirms Time Machine ran recently',
		rrule: 'FREQ=DAILY;BYHOUR=18;BYMINUTE=0',
		prompt:
			'Check Time Machine with `tmutil latestbackup` and `tmutil listbackups | tail -3`. Tell me when the last backup finished and warn me clearly if it is more than 3 days old or the destination is unavailable.'
	},
	{
		id: 'mac-downloads',
		os: 'macos',
		name: 'Organize Downloads',
		description: 'Sorts the Downloads folder into a clean plan',
		rrule: 'FREQ=WEEKLY;BYDAY=FR;BYHOUR=17;BYMINUTE=30',
		prompt:
			'List the files in ~/Downloads and group them by type (documents, images, installers, archives, other). Propose a tidy folder structure and the `mv` commands to apply it. Do not move or delete anything until I confirm.'
	},

	// ---------------------------------------------------------------- Kali
	{
		id: 'kali-update',
		os: 'kali',
		name: 'Kali update & tool audit',
		description: 'Pending upgrades and outdated pentest tools',
		rrule: 'FREQ=WEEKLY;BYDAY=MO;BYHOUR=8;BYMINUTE=0',
		prompt:
			'On this Kali system run `sudo apt update` and `apt list --upgradable`. Summarize pending upgrades, highlight security-relevant tools (metasploit-framework, nmap, burpsuite, sqlmap, john, hashcat, wireshark) that have updates, and give me the safe command sequence to upgrade. Do not run the upgrade yourself.'
	},
	{
		id: 'kali-exposure',
		os: 'kali',
		name: 'Own-host exposure audit',
		description: 'Listening ports and services on this machine only',
		rrule: 'FREQ=WEEKLY;BYDAY=WE;BYHOUR=8;BYMINUTE=30',
		prompt:
			'Audit the exposure of THIS machine only: run `ss -tulpn`, list enabled services (`systemctl list-unit-files --state=enabled`), and the firewall state (`sudo ufw status` or `nft list ruleset`). Explain every listening port, flag anything that should not be exposed, and recommend hardening steps.'
	},
	{
		id: 'kali-authlog',
		os: 'kali',
		name: 'Auth log review',
		description: 'Failed logins and sudo activity from the last day',
		rrule: 'FREQ=DAILY;BYHOUR=7;BYMINUTE=30',
		prompt:
			'Review authentication activity of the last 24 hours on this machine (`journalctl -u ssh --since yesterday`, `last -n 20`, `lastb -n 20` or /var/log/auth.log, and sudo usage). Summarize failed logins by source IP, unusual sudo commands and new sessions. Flag anything suspicious.'
	},
	{
		id: 'kali-scope-scan',
		os: 'kali',
		name: 'Authorized scope recon report',
		description: 'Scans only targets you list, then writes a report',
		rrule: 'FREQ=WEEKLY;BYDAY=TH;BYHOUR=20;BYMINUTE=0',
		prompt:
			'Authorized testing only. Targets in scope: {{scope | textarea:required}}. Confirm each target is within the scope above before touching it, then run a light `nmap -sV --top-ports 100` scan per target, saving output under ~/engagements/$(date +%F)/. Produce a report: open ports, service versions, likely issues and recommended next steps. Never scan anything outside the listed scope.'
	},
	{
		id: 'kali-notes-backup',
		os: 'kali',
		name: 'Engagement notes backup',
		description: 'Archives the engagements folder with a checksum',
		rrule: 'FREQ=DAILY;BYHOUR=22;BYMINUTE=0',
		prompt:
			"Create a compressed archive of ~/engagements (tar czf with today's date in the name) in ~/backups, write a sha256 checksum next to it, keep only the 14 newest archives, and report the archive size and checksum."
	},

	// ---------------------------------------------------------------- Any
	{
		id: 'any-briefing',
		os: 'any',
		name: 'Daily briefing',
		description: 'Priorities and a plan for the day',
		rrule: 'FREQ=WEEKLY;BYDAY=MO,TU,WE,TH,FR;BYHOUR=9;BYMINUTE=0',
		prompt:
			"Give me a daily briefing: today's date, the 3 most important priorities based on my recent chats, a time-blocked plan for the day and one thing I may be forgetting."
	},
	{
		id: 'any-recap',
		os: 'any',
		name: 'Weekly recap',
		description: 'What got done and what is next',
		rrule: 'FREQ=WEEKLY;BYDAY=FR;BYHOUR=17;BYMINUTE=0',
		prompt:
			'Recap my week from my recent chats: what I worked on, decisions made, open questions, and a prioritized list of next steps for Monday.'
	}
];
