import json
import os
from collections import Counter, defaultdict

import requests

from chgksuite.common import (
    ChgksuiteError,
    compose_4s,
    custom_csv_to_results,
    load_settings,
    xlsx_to_results,
)
from chgksuite.composer.composer_common import BaseExporter


class StatsAdder(BaseExporter):
    @staticmethod
    def patch_question(question, message):
        if "comment" not in question:
            question["comment"] = message
        elif isinstance(question["comment"], str):
            question["comment"] += "\n" + message
        elif isinstance(question["comment"], list):
            if len(question["comment"]) > 1:
                if isinstance(question["comment"][1], list):
                    question["comment"][1].append(message)
                else:
                    question["comment"].append(message)
            else:
                question["comment"].append(message)

    @staticmethod
    def get_tournament_results(id_, include_flags=False):
        api_url = load_settings().get("rating_api_url", "https://api.rating.chgk.info")
        params = {"includeMasksAndControversials": 1}
        if include_flags:
            params["includeTeamFlags"] = 1
        response = requests.get(
            f"{api_url.rstrip('/')}/tournaments/{id_}/results.json", params=params
        )
        return response.json()

    def process_tournament(self, results, flags=()):
        for res in results:
            if not res.get("mask"):
                continue
            groups = {None}
            if flags:
                groups.update(
                    flag["shortName"]
                    for flag in res.get("flags") or ()
                    if flag["shortName"] in flags
                )
            for group in groups:
                self.total_teams[group] += 1
            name = res["current"]["name"]
            mask = list(res["mask"])
            if self.args.question_range:
                start, end = self.args.question_range.split("-")
                start = int(start)
                end = int(end)
            else:
                start = 0
                end = 9999
            qnum = 1
            for i, q in enumerate(mask):
                if not start <= (i + 1) <= end:
                    continue
                if q == "1":
                    for group in groups:
                        self.q_counter[group, qnum] += 1
                        if group is not None or not flags:
                            self.q_to_teams[group, qnum].add(name)
                qnum += 1

    def export(self, outfilename):
        self.q_to_teams = defaultdict(set)
        self.total_teams = Counter()
        self.q_counter = Counter()
        flags = {}
        if self.args.rating_ids:
            flag_arg = getattr(self.args, "rating_flags", None) or ""
            flags = dict.fromkeys(x.strip() for x in flag_arg.split(",") if x.strip())
            ids = [x.strip() for x in self.args.rating_ids.split(",") if x.strip()]
            for id_ in ids:
                results = self.get_tournament_results(id_, include_flags=bool(flags))
                self.process_tournament(results, flags)
        elif self.args.custom_csv:
            filenames = self.args.custom_csv
            if "," not in filenames:
                filenames = [filenames]
            elif all(os.path.isfile(x) for x in filenames.split(",")):
                filenames = filenames.split(",")
            else:
                filenames = [filenames]
            for filename in filenames:
                if filename.lower().endswith(".csv"):
                    results = custom_csv_to_results(
                        filename,
                        logger=self.logger,
                        **json.loads(self.args.custom_csv_args),
                    )
                elif filename.lower().endswith(".xlsx"):
                    results = xlsx_to_results(filename, logger=self.logger)
                self.process_tournament(results)
        active_flags = []
        for flag in flags:
            if self.total_teams[flag]:
                active_flags.append(flag)
            else:
                self.logger.warning("No team results for tournament flag %r.", flag)
        if not self.total_teams[None]:
            raise ChgksuiteError("No team results available to add statistics.")
        qnumber = 1
        label = self.labels["general"]["right_answers_for_stats"]
        for element in self.structure:
            if element[0] != "Question" or str(element[1].get("number")).startswith(
                "0"
            ):
                continue
            for flag in (*active_flags, None):
                scored_teams = self.q_counter[flag, qnumber]
                total_teams = self.total_teams[flag]
                share = scored_teams / total_teams
                line_label = f"{label} {flag}" if flag is not None else label
                message = f"{line_label}: {scored_teams}/{total_teams} ({round(share * 100)}%)"
                if (flag is not None or not flags) and (
                    0 < scored_teams <= self.args.team_naming_threshold
                ):
                    teams = ", ".join(sorted(self.q_to_teams[flag, qnumber]))
                    message += f" ({teams})"
                self.patch_question(element[1], message)
            qnumber += 1
        with open(outfilename, "w", encoding="utf8") as f:
            f.write(compose_4s(self.structure, args=self.args))
            self.logger.info(f"Output: {outfilename}")
