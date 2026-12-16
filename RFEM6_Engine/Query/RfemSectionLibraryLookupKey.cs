/*
 * This file is part of the Buildings and Habitats object Model (BHoM)
 * Copyright (c) 2015 - 2027, the respective contributors. All rights reserved.
 *
 * Each contributor holds copyright over their respective contributions.
 * The project versioning (Git) records all such contribution source information.
 *
 *
 * The BHoM is free software: you can redistribute it and/or modify
 * it under the terms of the GNU Lesser General Public License as published by
 * the Free Software Foundation, either version 3.0 of the License, or
 * (at your option) any later version.
 *
 * The BHoM is distributed in the hope that it will be useful,
 * but WITHOUT ANY WARRANTY; without even the implied warranty of
 * MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE. See the
 * GNU Lesser General Public License for more details.
 *
 * You should have received a copy of the GNU Lesser General Public License
 * along with this code. If not, see <https://www.gnu.org/licenses/lgpl-3.0.html>.
 */

using System.ComponentModel;
using System.Text.RegularExpressions;
using BH.oM.Base.Attributes;

namespace BH.Engine.Adapters.RFEM6
{
    public static partial class Query
    {
        /***************************************************/
        /**** Private Fields                            ****/
        /***************************************************/

        private static readonly Regex CompactAlphanumeric = new Regex(
            @"[^a-zA-Z0-9]",
            RegexOptions.CultureInvariant);

        private static readonly Regex RfemHeCatalogueName = new Regex(
            @"^HE(?<variant>AA|BB|A|B|M|C)(?<size>\d+(?:\.\d+)?)$",
            RegexOptions.IgnoreCase | RegexOptions.CultureInvariant);

        private static readonly Regex BhomHeCompactName = new Regex(
            @"^HE(?<size>\d+(?:\.\d+)?)(?<variant>[A-Z]{1,2})$",
            RegexOptions.IgnoreCase | RegexOptions.CultureInvariant);

        // A trailing ".0" is how the BHoM steel datasets write a whole millimetre (L 80x80x10.0). It is not a different size.
        private static readonly Regex InsignificantDecimal = new Regex(
            @"(\d+)\.0+(?!\d)",
            RegexOptions.CultureInvariant);

        // RFEM writes a square hollow section as SHS 180x8. The BHoM library repeats the outer size: SHS180x180x8.0.
        private static readonly Regex SquareHollowShorthand = new Regex(
            @"^SHS\s+(?<size>\d+(?:\.\d+)?)\s*[xX/]\s*(?<thickness>\d+(?:\.\d+)?)\s*$",
            RegexOptions.IgnoreCase | RegexOptions.CultureInvariant);

        /***************************************************/
        /**** Public Methods                            ****/
        /***************************************************/

        [Description("Returns an alphanumeric key used to match an RFEM cross-section name to BHoM steel library entries.")]
        [Input("rfemSectionName", "RFEM cross-section name, including optional catalogue suffix after '|'.")]
        [Output("lookupKey", "Compact name aligned with BHoM EU steel naming (for example HEB 800 becomes HE800B).")]
        public static string RfemSectionLibraryLookupKey(this string rfemSectionName)
        {
            if (string.IsNullOrWhiteSpace(rfemSectionName))
                return string.Empty;

            string stem = StripInsignificantDecimals(RfemNameStem(rfemSectionName));
            Match squareHollow = SquareHollowShorthand.Match(stem);
            if (squareHollow.Success)
                stem = $"SHS {squareHollow.Groups["size"].Value}x{squareHollow.Groups["size"].Value}x{squareHollow.Groups["thickness"].Value}";

            string compact = CompactAlphanumeric.Replace(stem, string.Empty);
            if (string.IsNullOrEmpty(compact))
                return string.Empty;

            Match rfemHe = RfemHeCatalogueName.Match(compact);
            if (rfemHe.Success)
            {
                string variant = rfemHe.Groups["variant"].Value.ToUpperInvariant();
                string size = rfemHe.Groups["size"].Value;
                return $"HE{size}{variant}";
            }

            Match bhomHe = BhomHeCompactName.Match(compact);
            if (bhomHe.Success)
                return compact.ToUpperInvariant();

            return compact.ToUpperInvariant();
        }

        /***************************************************/
        /**** Private Methods                           ****/
        /***************************************************/

        private static string RfemNameStem(string rfemName)
        {
            return rfemName.Split('|')[0].Trim();
        }

        private static string StripInsignificantDecimals(string name)
        {
            return InsignificantDecimal.Replace(name, "$1");
        }

        /***************************************************/
    }
}

